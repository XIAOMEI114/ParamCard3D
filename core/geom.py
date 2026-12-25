# -*- coding: utf-8 -*-
"""Geometry helpers shared by preview + PDMS export.

Three.js axes -> PDMS axes:  E = x, N = -z, U = y   (mm = m * 1000)
Detail meshes live in equipment-local three.js coordinates (metres), same as
legacy geo.json: {part, type: Box|Cylinder|Cone|Torus|Sphere, pos:[x,y,z],
rot: 3x3 row-major, params:{...}, material}.
"""
import math

I3 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
M = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
S_CYL = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]

# outward normal -> right-handed orthogonal frame (columns = local X, Y, Z)
DIR_Q = {
    '+U': I3,
    '+N': [[0, 1, 0], [0, 0, 1], [1, 0, 0]],
    '-U': [[1, 0, 0], [0, -1, 0], [0, 0, -1]],
    '-E': [[0, 0, -1], [-1, 0, 0], [0, 1, 0]],
    '+E': [[0, 0, 1], [1, 0, 0], [0, 1, 0]],
}
AX = ['X', 'Y', 'Z']


def mmul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def col(A, j):
    return [A[0][j], A[1][j], A[2][j]]


def near(a, b, e=1e-5):
    return abs(a - b) <= e


def num(v):
    v = round(v, 2)
    if v == 0:
        v = 0.0
    s = ('%.2f' % v).rstrip('0').rstrip('.')
    return s if s not in ('-0', '') else '0'


def ang(v):
    s = ('%.4f' % v).rstrip('0').rstrip('.')
    return s if s not in ('-0', '') else '0'


def direction_desc(v):
    comps = [v[0], v[1], v[2]]
    for i in range(3):
        if abs(comps[i]) < 1e-7:
            comps[i] = 0.0
    n = math.sqrt(sum(c * c for c in comps))
    comps = [c / n for c in comps]
    order = sorted(range(3), key=lambda i: -abs(comps[i]))
    i0, i1, i2 = order
    a, b, c = abs(comps[i0]), abs(comps[i1]), abs(comps[i2])
    A = ('-' if comps[i0] < 0 else '') + AX[i0]
    B = ('-' if comps[i1] < 0 else '') + AX[i1]
    C = ('-' if comps[i2] < 0 else '') + AX[i2]
    alpha = math.degrees(math.atan2(b, a)) if b > 0 else 0.0
    beta = math.degrees(math.atan2(c, math.hypot(a, b))) if c > 0 else 0.0
    out = A
    if alpha > 1e-4:
        out += ' ' + ang(alpha) + ' ' + B
    if beta > 1e-4:
        out += ' ' + ang(beta) + ' ' + C
    return out


def ori_line(Q):
    ident = all(near(Q[i][j], I3[i][j], 1e-6) for i in range(3) for j in range(3))
    if ident:
        return None
    qy, qz = col(Q, 1), col(Q, 2)
    qx = col(Q, 0)
    cross_yz = [qy[1] * qz[2] - qy[2] * qz[1], qy[2] * qz[0] - qy[0] * qz[2], qy[0] * qz[1] - qy[1] * qz[0]]
    assert max(abs(cross_yz[i] - qx[i]) for i in range(3)) < 1e-4, (Q, cross_yz, qx)
    return 'ORI Y is %s and Z is %s' % (direction_desc(qy), direction_desc(qz))


def t2p(p):
    """three.js local (m) -> PDMS local (mm): E=x, N=-z, U=y"""
    return (p[0] * 1000.0, -p[2] * 1000.0, p[1] * 1000.0)


def _corner_points(m):
    """corners of the mesh's local bounding box in three.js mesh-local metres."""
    t = m['type']
    p = m['params']
    if t == 'Box':
        hx, hy, hz = p['w'] / 2.0, p['h'] / 2.0, p['d'] / 2.0
        return [(sx * hx, sy * hy, sz * hz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    if t in ('Cylinder', 'Cone'):
        r = max(p.get('rt', 0.0), p.get('rb', 0.0))
        h = p['h'] / 2.0
        return [(sx * r, sy * h, sz * r) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    if t == 'Torus':
        r = p['R'] + p['tube']
        return [(sx * r, sy * r, sz * p['tube']) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    if t == 'Sphere':
        r = p['r']
        return [(sx * r, sy * r, sz * r) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    raise ValueError('unsupported mesh type %r' % (t,))


def mesh_points_pdms_local_mm(m):
    """mesh -> its bounding-box corners in PDMS equipment-local mm (E, N, U)."""
    R = m['rot']
    pos = m['pos']
    out = []
    for x, y, z in _corner_points(m):
        wx = pos[0] + R[0][0] * x + R[0][1] * y + R[0][2] * z
        wy = pos[1] + R[1][0] * x + R[1][1] * y + R[1][2] * z
        wz = pos[2] + R[2][0] * x + R[2][1] * y + R[2][2] * z
        out.append((wx * 1000.0, -wz * 1000.0, wy * 1000.0))
    return out


def meshes_bbox_pdms_local_mm(meshes):
    """[(E0,N0,U0),(E1,N1,U1)] union bbox of meshes in PDMS equipment-local mm."""
    lo = [1e30, 1e30, 1e30]
    hi = [-1e30, -1e30, -1e30]
    for m in meshes:
        for e, n, u in mesh_points_pdms_local_mm(m):
            if e < lo[0]: lo[0] = e
            if n < lo[1]: lo[1] = n
            if u < lo[2]: lo[2] = u
            if e > hi[0]: hi[0] = e
            if n > hi[1]: hi[1] = n
            if u > hi[2]: hi[2] = u
    return (lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2])
