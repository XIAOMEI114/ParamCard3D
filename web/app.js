/* =====================================================================
   设备参数卡 · 3D 预览与 PDMS Dblisting 导出  (Three.js r128, 本地离线)
   流程：参数卡(JSON) -> 校验 -> 3D 精细预览(管口/定位点可见) -> 人工确认
        -> 服务端 core/export_pdms.py -> out/<name>.txt -> PDMS $M/... 导入
   场景坐标：x = E, y = U(向上), z = -N ；单位 m（详情几何库为设备局部坐标）
   ===================================================================== */
(function () {
  'use strict';

  /* ------------------------------------------------- desktop shell (server.py token) */
  if (window.__API_TOKEN) {
    (function () {
      var orig = window.fetch.bind(window);
      window.fetch = function (url, opts) {
        opts = opts ? Object.assign({}, opts) : {};
        var h = new Headers(opts.headers || {});
        h.set('X-API-Token', window.__API_TOKEN);
        opts.headers = h;
        return orig(url, opts);
      };
    })();
  }
  function desktopActions(file, downloadUrl, reportFile, reportUrl) {
    return '<a href="' + esc(downloadUrl) + '">下载 ' + esc(file) + '</a>'
      + (reportFile && reportUrl ? ' · <a href="' + esc(reportUrl) + '">下载工程报告 ' + esc(reportFile) + '</a>' : '')
      + ' · <button type="button" class="link-btn" data-act="open-out">打开导出目录</button>';
  }

  var $ = function (id) { return document.getElementById(id); };
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function num(v, d) { return (v == null || isNaN(v)) ? '—' : (+v).toFixed(d == null ? 1 : d).replace(/\.0+$/, '').replace(/(\.\d*?)0+$/, '$1'); }
  function apiGet(url) { return fetch(url).then(function (r) { return r.json(); }); }
  function apiPost(url, body) {
    return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) { return r.json(); });
  }

  /* ------------------------------------------------------------ state */
  var S = {
    cards: [], selected: [], active: null, overrides: {}, docs: {}, base: {}, scene: null,
    sceneErr: [], exporting: false, snapshotting: false, snapshots: null, frameKey: '', seq: 0, outDirty: false,
    pendingSel: null, pendingKeepMsg: false, selUd: null, inspMsg: '',
    kindPick: null, kindWhole: false, typeMsg: '', selId: null, typeFetching: {}, typeErr: {}, typeApplying: false
  };

  /* ------------------------------------------------------------ three.js */
  var fallback = $('fallback'), stage = $('stage');
  var renderer = null;
  try {
    if (!window.THREE) throw new Error('no THREE');
    renderer = new THREE.WebGLRenderer({ canvas: $('scene'), antialias: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.outputEncoding = THREE.sRGBEncoding;
  } catch (e) {
    fallback.style.display = 'flex';
    return;
  }

  var scene = new THREE.Scene();
  scene.background = new THREE.Color(0xe9eef4);
  scene.fog = new THREE.Fog(0xe9eef4, 70, 190);

  var camera = new THREE.PerspectiveCamera(40, 1, 0.05, 600);
  camera.position.set(6, 8, 14);

  var controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.rotateSpeed = 0.85;
  controls.zoomSpeed = 0.95;
  controls.panSpeed = 0.8;
  controls.minDistance = 0.8;
  controls.maxDistance = 120;
  controls.maxPolarAngle = Math.PI * 0.497;
  controls.autoRotateSpeed = 1.1;
  controls.target.set(0, 2, 0);

  scene.add(new THREE.HemisphereLight(0xffffff, 0x8496a8, 0.66));
  var sun = new THREE.DirectionalLight(0xfff4e4, 0.95);
  sun.position.set(-9, 16, -11);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.near = 2;
  sun.shadow.camera.far = 70;
  sun.shadow.camera.left = -22; sun.shadow.camera.right = 22;
  sun.shadow.camera.top = 22; sun.shadow.camera.bottom = -22;
  sun.shadow.bias = -0.0006;
  sun.shadow.normalBias = 0.03;
  scene.add(sun); scene.add(sun.target);
  var fill = new THREE.DirectionalLight(0xdbe9ff, 0.3);
  fill.position.set(14, 9, 12);
  scene.add(fill);

  // ground + grid
  (function () {
    var gmat = new THREE.MeshStandardMaterial({ color: 0xdfe6ee, roughness: 0.97, metalness: 0 });
    var ground = new THREE.Mesh(new THREE.PlaneGeometry(220, 220), gmat);
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.002;
    ground.receiveShadow = true;
    scene.add(ground);
    var grid = new THREE.GridHelper(60, 60, 0x9fb1c4, 0xc7d3e0);
    grid.position.y = 0.001;
    grid.material.transparent = true; grid.material.opacity = 0.55;
    scene.add(grid);
  })();

  // groups (rebuilt when the scene changes)
  var root = new THREE.Group(); scene.add(root);          // detail meshes
  var overlayG = new THREE.Group(); scene.add(overlayG);  // coarse PDMS shapes
  var nozzleG = new THREE.Group(); scene.add(nozzleG);    // nozzle bodies / markers
  var datumG = new THREE.Group(); scene.add(datumG);      // PDMS datums
  var labelG = new THREE.Group(); scene.add(labelG);      // nozzle name labels
  var selTriadG = new THREE.Group(); scene.add(selTriadG); // E/N/U triad at selected object's absolute POS
  overlayG.visible = false;
  datumG.visible = false;
  var pickables = [];
  var selectionBox = null;
  var nozzleVisuals = {};   /* nozzle name -> { g, body, ring, cone, label, n, dir, eqOffset, meshes } for local slider preview */

  /* ------------------------------------------------------------ materials */
  var HEX = {
    frp: '#d9cdb0', frpDark: '#b6a887', frpRoof: '#c7b998', frpLight: '#e2d7bd', conc: '#b5b3a9',
    towerSteel: '#586a78', galv: '#a3afb9', darkGap: '#2b353d', louver: '#c8b995',
    pipe: '#2a6bcc', pipeDeep: '#1f53a0', motor: '#2c3944', blade: '#f2f4f5',
    doorFrame: '#7c4e24', doorPanel: '#dfc58d', hood: '#d2c4a3',
    shell: '#c9d2d8', shellEnd: '#b6c0c7', band: '#94a1a9', skid: '#4a5761',
    burnerBody: '#2e3c48', orange: '#e06528', black: '#22292f', duct: '#98a3aa',
    preheater: '#b3bdc3', glass: '#2e3b45', frame: '#4d5a64', chimney: '#86929a',
    nozzle: '#2a6bcc', nozzleDeep: '#1d4f9c', brass: '#b07f33', red: '#c9432f', blower: '#4d7893',
    eqshell: '#9cb8c9', eqhead: '#84a2b4', eqskirt: '#6f8899', pumpcase: '#b08a5a'
  };
  var PIPE_COLORS = ['#1f5fd0', '#12856d', '#c06a12', '#7d43c4', '#b02f63'];
  var matCache = {};
  function getMat(key) {
    if (matCache[key]) return matCache[key];
    var col = HEX[key];
    if (!col && key.indexOf('grp:') === 0) {
      var n = 0; for (var i = 0; i < key.length; i++) n = (n * 31 + key.charCodeAt(i)) % 997;
      col = PIPE_COLORS[n % PIPE_COLORS.length];
    }
    var m = new THREE.MeshStandardMaterial({ color: new THREE.Color(col || '#9aa7b3'), roughness: 0.78, metalness: 0.06 });
    m.side = THREE.DoubleSide;
    m.userData.__cached = true;
    matCache[key] = m;
    return m;
  }

  /* ------------------------------------------------------------ labels */
  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y); ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r); ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h); ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r); ctx.quadraticCurveTo(x, y, x + r, y); ctx.closePath();
  }
  function makeLabel(text, opt) {
    opt = opt || {};
    var fs = 26, pad = 9;
    var cv = document.createElement('canvas'), ctx = cv.getContext('2d');
    var font = '600 ' + fs + 'px "Segoe UI","Microsoft YaHei",sans-serif';
    ctx.font = font;
    var w = Math.ceil(ctx.measureText(text).width) + pad * 2, h = fs + pad * 2;
    cv.width = w; cv.height = h;
    ctx = cv.getContext('2d'); ctx.font = font;
    ctx.fillStyle = opt.bg || 'rgba(8,44,70,0.86)';
    roundRect(ctx, 0, 0, w, h, 10); ctx.fill();
    if (opt.border) { ctx.strokeStyle = opt.border; ctx.lineWidth = 3; roundRect(ctx, 1.5, 1.5, w - 3, h - 3, 9); ctx.stroke(); }
    ctx.fillStyle = opt.color || '#fff'; ctx.textBaseline = 'middle';
    ctx.fillText(text, pad, h / 2 + 1);
    var tex = new THREE.CanvasTexture(cv); tex.minFilter = THREE.LinearFilter;
    var mat = new THREE.SpriteMaterial({ map: tex, depthTest: false, depthWrite: false, transparent: true });
    var sp = new THREE.Sprite(mat);
    var s = opt.scale || 0.0052;
    sp.scale.set(w * s, h * s, 1);
    sp.renderOrder = 30;
    return sp;
  }

  /* ------------------------------------------------------------ coordinate axes
     World convention (same as core/geom.py t2p + file header): x = E(东), y = U(上), z = -N(北).
     Three cues: (1) triad at site origin (0,0,0), (2) triad at selected object's absolute position,
     (3) corner orientation gizmo (separate canvas, rotates with the camera; not in 验收图). */
  var AXIS_INFO = [
    { k: 'E', cn: '东', dir: [1, 0, 0], hex: 0xd9423a, bg: 'rgba(184,42,36,.94)', bd: 'rgba(255,170,160,.85)', css: '#c9332b' },
    { k: 'N', cn: '北', dir: [0, 0, -1], hex: 0x1f9a5a, bg: 'rgba(20,124,66,.94)', bd: 'rgba(150,235,185,.85)', css: '#16864c' },
    { k: 'U', cn: '上', dir: [0, 1, 0], hex: 0x2f6fd0, bg: 'rgba(30,88,184,.94)', bd: 'rgba(160,205,255,.85)', css: '#245fc0' }
  ];
  function makeAxisArrow(a, len, rad) {
    var g = new THREE.Group();
    // annotation-style: always drawn on top of geometry (a triad anchored on a wall face must not disappear inside it)
    var mat = new THREE.MeshBasicMaterial({ color: a.hex, depthTest: false, depthWrite: false, transparent: true, opacity: 0.94 });
    var dir = new THREE.Vector3(a.dir[0], a.dir[1], a.dir[2]);
    var q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
    var headLen = len * 0.24;
    var shaft = new THREE.Mesh(new THREE.CylinderGeometry(rad, rad, Math.max(len - headLen, 0.01), 10), mat);
    shaft.quaternion.copy(q);
    shaft.position.copy(dir).multiplyScalar((len - headLen) / 2);
    shaft.renderOrder = 44;
    g.add(shaft);
    var tip = new THREE.Mesh(new THREE.ConeGeometry(rad * 2.7, headLen, 14), mat);
    tip.quaternion.copy(q);
    tip.position.copy(dir).multiplyScalar(len - headLen / 2);
    tip.renderOrder = 44;
    g.add(tip);
    return g;
  }
  function makeAxisTriad(len, rad, labelScale, withCn) {
    var g = new THREE.Group();
    AXIS_INFO.forEach(function (a) {
      g.add(makeAxisArrow(a, len, rad));
      var sp = makeLabel(a.k + (withCn ? ' ' + a.cn : ''), { bg: a.bg, border: a.bd, scale: labelScale });
      sp.position.set(a.dir[0] * (len + 0.3), a.dir[1] * (len + 0.3), a.dir[2] * (len + 0.3));
      sp.renderOrder = 45;
      g.add(sp);
    });
    return g;
  }
  var worldAxesG = makeAxisTriad(2.2, 0.045, 0.0074, true);  // site origin
  worldAxesG.position.y = 0.03;
  scene.add(worldAxesG);
  function buildSelTriad(pos) {
    clearGroup(selTriadG);
    if (!pos) return;
    var g = makeAxisTriad(1.7, 0.045, 0.0068, false);
    g.add(new THREE.Mesh(new THREE.SphereGeometry(0.1, 12, 10), new THREE.MeshBasicMaterial({ color: 0x203247 })));
    g.position.set(pos[0], pos[1], pos[2]);
    selTriadG.add(g);
  }
  function makeGizmoText(text, css) {
    var cv = document.createElement('canvas'); cv.width = 64; cv.height = 64;
    var ctx = cv.getContext('2d');
    ctx.font = '800 46px "Segoe UI",Arial,sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.lineWidth = 7; ctx.strokeStyle = 'rgba(255,255,255,.96)';
    ctx.strokeText(text, 32, 35);
    ctx.fillStyle = css; ctx.fillText(text, 32, 35);
    var tex = new THREE.CanvasTexture(cv); tex.minFilter = THREE.LinearFilter;
    return new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, depthWrite: false, transparent: true }));
  }
  var gizmo = (function () {
    var cv = $('axis-gizmo'), r = null;
    if (!cv || !renderer) return null;
    try {
      r = new THREE.WebGLRenderer({ canvas: cv, alpha: true, antialias: true });
      r.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      r.setSize(94, 94, false);
      r.setClearColor(0x000000, 0);
    } catch (e) { cv.style.display = 'none'; return null; }
    var sc = new THREE.Scene();
    var cam = new THREE.PerspectiveCamera(32, 1, 0.1, 20);
    AXIS_INFO.forEach(function (a) {
      sc.add(makeAxisArrow(a, 0.95, 0.05));
      var sp = makeGizmoText(a.k, a.css);
      sp.scale.set(0.74, 0.74, 1);
      sp.position.set(a.dir[0] * 1.2, a.dir[1] * 1.2, a.dir[2] * 1.2);
      sp.renderOrder = 46;
      sc.add(sp);
    });
    var back = new THREE.Vector3(), dist = 5.6;
    return {
      render: function () {
        // same world orientation as the main camera, looking at the gizmo origin
        back.set(0, 0, 1).applyQuaternion(camera.quaternion).multiplyScalar(dist);
        cam.position.copy(back);
        cam.quaternion.copy(camera.quaternion);
        r.render(sc, cam);
      }
    };
  })();

  /* ------------------------------------------------------------ scene build */
  function clearGroup(g) {
    for (var i = g.children.length - 1; i >= 0; i--) {
      var c = g.children[i];
      g.remove(c);
      c.traverse(function (o) {
        if (o.geometry) o.geometry.dispose();
        var m = o.material;
        if (m && !(m.userData && m.userData.__cached)) {
          if (m.map) m.map.dispose();
          m.dispose();
        }
      });
    }
  }
  function clearStage() {
    [root, overlayG, nozzleG, datumG, labelG, selTriadG].forEach(clearGroup);
    if (selectionBox) { scene.remove(selectionBox); selectionBox.geometry.dispose(); selectionBox.material.dispose(); selectionBox = null; }
    pickables = [];
    nozzleVisuals = {};
  }
  function clearSelection() {
    if (selectionBox) { scene.remove(selectionBox); selectionBox.geometry.dispose(); selectionBox.material.dispose(); selectionBox = null; }
    clearGroup(selTriadG);
  }

  /* H-section preview: solid box -> top/bottom flanges + web (detail mesh itself stays one Box
     for PDMS export; only the three.js preview geometry is refined). */
  function mergeBoxes(parts) {
    var pos = [], norm = [];
    parts.forEach(function (b) {
      var g = new THREE.BoxGeometry(b.w, b.h, b.d);
      if (b.x || b.y || b.z) g.translate(b.x || 0, b.y || 0, b.z || 0);
      var ng = g.index ? g.toNonIndexed() : g;
      var pa = ng.attributes.position.array, na = ng.attributes.normal.array;
      for (var i = 0; i < pa.length; i++) { pos.push(pa[i]); norm.push(na[i]); }
      g.dispose();
      if (ng !== g) ng.dispose();
    });
    var geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute('normal', new THREE.Float32BufferAttribute(norm, 3));
    return geo;
  }
  function hsecGeometry(p, hs) {
    var w = p.w, h = p.h, d = p.d;
    var tf = Math.min(hs.tf || 0.01, h * 0.35);
    var tw = Math.min(hs.tw || 0.008, Math.min(w, d) * 0.6);
    var yf = (h - tf) / 2, yw = h - 2 * tf;
    var fl1 = { w: w, h: tf, d: d, y: yf }, fl2 = { w: w, h: tf, d: d, y: -yf };
    var web = (w >= d) ? { w: w, h: yw, d: tw } : { w: tw, h: yw, d: d };
    return mergeBoxes([fl1, fl2, web]);
  }

  function meshFromDetail(m, eqName, eidx, matKey) {
    var p = m.params, geo;
    if (m.type === 'Box') geo = (m.hsec && p.h > 0.12 && p.h < 1.5) ? hsecGeometry(p, m.hsec) : new THREE.BoxGeometry(p.w, p.h, p.d);
    else if (m.type === 'Cylinder') geo = new THREE.CylinderGeometry(p.rt, p.rb, p.h, Math.min(p.seg || 24, 48), 1, !!p.open);
    else if (m.type === 'Torus') geo = new THREE.TorusGeometry(p.R, p.tube, Math.min(p.rs || 8, 16), Math.min(p.ts || 36, 64), p.arc || Math.PI * 2);
    else if (m.type === 'Sphere') geo = new THREE.SphereGeometry(p.r, 16, 12);
    else return null;
    var mesh = new THREE.Mesh(geo, getMat(matKey || m.material));
    var R = m.rot, pos = m.pos;
    mesh.matrixAutoUpdate = false;
    mesh.matrix.set(R[0][0], R[0][1], R[0][2], pos[0],
                    R[1][0], R[1][1], R[1][2], pos[1],
                    R[2][0], R[2][1], R[2][2], pos[2],
                    0, 0, 0, 1);
    mesh.castShadow = true; mesh.receiveShadow = true;
    mesh.userData = { kind: 'mesh', mesh: m, eqName: eqName, eidx: eidx };
    return mesh;
  }

  function buildCoarse(eq, c) {
    var geo;
    if (c.shape === 'box') geo = new THREE.BoxGeometry(c.size[0], c.size[1], c.size[2]);
    else {
      geo = new THREE.CylinderGeometry(c.dia / 2, c.dia / 2, c.heig, 28, 1, false);
      if (c.axis === 'E') geo.rotateZ(Math.PI / 2);
      else if (c.axis === 'N') geo.rotateX(Math.PI / 2);
    }
    var col = 0xff6a1a;
    var g = new THREE.Group();
    g.position.set(eq.offset[0], eq.offset[1], eq.offset[2]);
    var fill = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.09, depthWrite: false }));
    fill.position.set(c.center[0], c.center[1], c.center[2]);
    fill.userData = { kind: 'coarse', coarse: c, eqName: eq.pdms.equipment };
    var edges = new THREE.LineSegments(new THREE.EdgesGeometry(geo, 12),
      new THREE.LineBasicMaterial({ color: col, transparent: true, opacity: 0.95 }));
    edges.position.copy(fill.position);
    g.add(fill); g.add(edges);
    overlayG.add(g);
  }

  function addNozzle(eq, n) {
    var g = new THREE.Group();
    var wx = eq.offset[0] + n.pos_local_m[0], wy = eq.offset[1] + n.pos_local_m[1], wz = eq.offset[2] + n.pos_local_m[2];
    g.position.set(wx, wy, wz);
    var col = n.tiein ? 0xff8a1f : 0x00a2e8;
    var dir = new THREE.Vector3(n.dir_three[0], n.dir_three[1], n.dir_three[2]).normalize();
    var qy = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
    var qz = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), dir);
    var r = n.radi / 1000, h = n.heig / 1000;
    var ud = { kind: 'nozzle', nozzle: n, eqName: n.owner };

    // true-size nozzle body: from the connection face (POS) inward (-dir) by HEIG
    var body = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 24, 1, false),
      new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.28, roughness: 0.45, metalness: 0.1 }));
    body.quaternion.copy(qy);
    body.position.copy(dir).multiplyScalar(-h / 2);
    body.userData = ud;
    g.add(body);

    // visible ring at the face + outward arrow (helps tiny nozzles to be found)
    var mr = Math.max(r * 1.22, 0.042);
    var ring = new THREE.Mesh(new THREE.TorusGeometry(mr, Math.max(mr * 0.16, 0.007), 8, 28),
      new THREE.MeshBasicMaterial({ color: col }));
    ring.quaternion.copy(qz);
    ring.userData = ud;
    g.add(ring);
    var cone = new THREE.Mesh(new THREE.ConeGeometry(Math.max(mr * 0.42, 0.02), 0.085, 12),
      new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.92 }));
    cone.quaternion.copy(qy);
    cone.position.copy(dir).multiplyScalar(0.085 / 2 + 0.006);
    cone.userData = ud;
    g.add(cone);

    nozzleG.add(g);
    pickables.push(body, ring, cone);

    var sp = makeLabel(n.name, {
      bg: n.tiein ? 'rgba(122,46,8,0.88)' : 'rgba(4,52,82,0.88)',
      border: n.tiein ? 'rgba(255,170,90,.75)' : 'rgba(110,205,255,.75)'
    });
    sp.position.set(wx + dir.x * 0.2, wy + dir.y * 0.2 + 0.11, wz + dir.z * 0.2);
    labelG.add(sp);
    nozzleVisuals[n.name] = { g: g, body: body, ring: ring, cone: cone, label: sp, n: n, dir: dir, eqOffset: eq.offset, meshes: [body, ring, cone] };
  }

  /* local, network-free preview while a nozzle slider is dragged (same formulas as addNozzle / _nozzle_json;
     the authoritative rebuild after release always comes from /api/scene) */
  function applyNozzleLocal(name, v) {
    var rec = nozzleVisuals[name];
    if (!rec) return false;
    var dir = rec.dir;
    var r = Math.max(v.radi, 0) / 1000, h = Math.max(v.heig, 0) / 1000;
    var mr = Math.max(r * 1.22, 0.042);
    rec.body.geometry.dispose();
    rec.body.geometry = new THREE.CylinderGeometry(r, r, Math.max(h, 0.001), 24, 1, false);
    rec.body.position.copy(dir).multiplyScalar(-h / 2);
    rec.ring.geometry.dispose();
    rec.ring.geometry = new THREE.TorusGeometry(mr, Math.max(mr * 0.16, 0.007), 8, 28);
    rec.cone.geometry.dispose();
    rec.cone.geometry = new THREE.ConeGeometry(Math.max(mr * 0.42, 0.02), 0.085, 12);
    rec.cone.position.copy(dir).multiplyScalar(0.085 / 2 + 0.006);
    var wx = rec.eqOffset[0] + v.pos[0], wy = rec.eqOffset[1] + v.pos[1], wz = rec.eqOffset[2] + v.pos[2];
    rec.g.position.set(wx, wy, wz);
    rec.label.position.set(wx + dir.x * 0.2, wy + dir.y * 0.2 + 0.11, wz + dir.z * 0.2);
    if (selectionBox && selectionBox.object && rec.meshes.indexOf(selectionBox.object) >= 0 && selectionBox.update) selectionBox.update();
    return true;
  }

  function addDatum(d) {
    var g = new THREE.Group();
    g.position.set(d.pos[0], d.pos[1], d.pos[2]);
    var s = 0.13;
    var geo = new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(-s, 0, 0), new THREE.Vector3(s, 0, 0),
      new THREE.Vector3(0, -s, 0), new THREE.Vector3(0, s, 0),
      new THREE.Vector3(0, 0, -s), new THREE.Vector3(0, 0, s)
    ]);
    g.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x7a3fd0 })));
    var dot = new THREE.Mesh(new THREE.OctahedronGeometry(0.05, 0),
      new THREE.MeshBasicMaterial({ color: 0x7a3fd0, transparent: true, opacity: 0.6 }));
    dot.userData = { kind: 'datum', datum: d };
    g.add(dot);
    datumG.add(g);
    pickables.push(dot);
  }

  function buildThree(sc) {
    clearStage();
    sc.equipments.forEach(function (eq, eidx) {
      var g = new THREE.Group();
      g.position.set(eq.offset[0], eq.offset[1], eq.offset[2]);
      eq.meshes.forEach(function (m) {
        var mk = m.grp ? ('grp:' + m.grp) : null;
        var obj = meshFromDetail(m, eq.pdms.equipment, eidx, mk);
        if (obj) { g.add(obj); pickables.push(obj); }
      });
      root.add(g);
      (eq.coarse || []).forEach(function (c) { buildCoarse(eq, c); });
      eq.nozzles.forEach(function (n) { addNozzle(eq, n); });
    });
    // tie-in nozzles belong to the piping EQUIPMENTs defined on the same card (same offset)
    sc.piping_equipments.forEach(function (p) {
      var eq = sc.equipments.filter(function (e) { return e.file === p.owner_file; })[0];
      if (eq) addNozzle(eq, p.nozzle);
    });
    sc.datums.forEach(addDatum);

    root.updateMatrixWorld(true);
    var key = S.selected.join('|');
    if (key !== S.frameKey) { S.frameKey = key; frameAll('iso'); }
    applyToggles();
  }

  function frameAll(view) {
    root.updateMatrixWorld(true);
    var bb = new THREE.Box3().setFromObject(root);
    if (bb.isEmpty()) { controls.target.set(0, 2, 0); return; }
    var c = bb.getCenter(new THREE.Vector3());
    var dirs = {
      iso: [0.68, 0.46, -0.6], front: [0.03, 0.16, -1], side: [1, 0.16, 0.02], top: [0.0001, 1, -0.001]
    };
    var d = dirs[view || 'iso'];
    var dir = new THREE.Vector3(d[0], d[1], d[2]).normalize();
    // exact perspective fit: far enough that all 8 bbox corners stay inside both the vertical
    // and horizontal field of view (a sphere-radius fit clips wide / flat models in front & top)
    var up0 = Math.abs(dir.y) > 0.985 ? new THREE.Vector3(0, 0, -1) : new THREE.Vector3(0, 1, 0);
    var right = new THREE.Vector3().crossVectors(up0, dir).normalize();
    var up = new THREE.Vector3().crossVectors(dir, right).normalize();
    var halfV = Math.tan(camera.fov * Math.PI / 360);
    var halfH = halfV * Math.max(camera.aspect || 1, 0.2);
    var dist = 0;
    var p = new THREE.Vector3();
    for (var i = 0; i < 8; i++) {
      p.set(i & 1 ? bb.max.x : bb.min.x, i & 2 ? bb.max.y : bb.min.y, i & 4 ? bb.max.z : bb.min.z).sub(c);
      var along = p.dot(dir);
      dist = Math.max(dist, Math.abs(p.dot(right)) / halfH + along, Math.abs(p.dot(up)) / halfV + along);
    }
    dist = Math.max(dist * 1.08, 1.2);
    camera.position.copy(c).addScaledVector(dir, dist);
    controls.target.copy(c);
    camera.near = Math.max(0.05, dist / 300);
    camera.far = Math.max(200, dist * 12);
    camera.updateProjectionMatrix();
    controls.update();
  }

  /* ------------------------------------------------------------ toggles */
  function applyToggles() {
    var nozzles = $('tg-nozzles').classList.contains('on');
    var labels = $('tg-labels').classList.contains('on');
    var datums = $('tg-datums').classList.contains('on');
    var coarse = $('tg-coarse').classList.contains('on');
    var axes = $('tg-axes').classList.contains('on');
    nozzleG.visible = nozzles;
    labelG.visible = nozzles && labels;
    datumG.visible = datums;
    overlayG.visible = coarse;
    worldAxesG.visible = axes;
    selTriadG.visible = axes;
  }
  function bindToggle(id) {
    var b = $(id);
    b.addEventListener('click', function () { b.classList.toggle('on'); applyToggles(); });
  }
  ['tg-nozzles', 'tg-labels', 'tg-datums', 'tg-coarse', 'tg-axes'].forEach(bindToggle);

  /* ------------------------------------------------------------ picking */
  var raycaster = new THREE.Raycaster();
  var ndc = new THREE.Vector2();
  function visChain(o) {
    while (o) { if (o.visible === false) return false; o = o.parent; }
    return true;
  }
  function pickAt(ev) {
    var rect = renderer.domElement.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    ndc.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    ndc.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(ndc, camera);
    var list = pickables.filter(visChain);
    var hits = raycaster.intersectObjects(list, false);
    return hits.length ? hits[0].object : null;
  }
  function tipText(ud) {
    if (!ud) return '';
    if (ud.kind === 'mesh') {
      var p = partOf(ud.eqName, ud.mesh.part);
      return '<b>' + esc(ud.eqName) + ' / ' + esc(ud.mesh.part) + '</b>' + (p ? ' · ' + esc(p.desc) : '');
    }
    if (ud.kind === 'nozzle') {
      var n = ud.nozzle;
      return '<b>NOZZLE ' + esc(n.name) + '</b>' + (n.tiein ? ' · 起管管口' : '') + '<br>' + esc(n.desc);
    }
    if (ud.kind === 'datum') return '<b>DATUM ' + esc(ud.datum.name) + '</b><br>' + esc(ud.datum.desc);
    if (ud.kind === 'coarse') return '<b>粗模 ' + esc(ud.eqName) + ' / ' + esc(ud.coarse.group) + '</b> · PDMS 将导出此形状';
    return '';
  }
  function partOf(eqName, pid) {
    if (!S.scene) return null;
    for (var i = 0; i < S.scene.equipments.length; i++) {
      var eq = S.scene.equipments[i];
      if (eq.pdms.equipment !== eqName) continue;
      for (var j = 0; j < eq.parts.length; j++) if (eq.parts[j].id === pid) return eq.parts[j];
    }
    return null;
  }
  function eqOf(eqName) {
    if (!S.scene) return null;
    for (var i = 0; i < S.scene.equipments.length; i++) if (S.scene.equipments[i].pdms.equipment === eqName) return S.scene.equipments[i];
    return null;
  }

  var tip = $('tooltip');
  var downPos = null;
  renderer.domElement.addEventListener('pointermove', function (ev) {
    var o = pickAt(ev);
    if (o) {
      tip.innerHTML = tipText(o.userData);
      tip.style.display = 'block';
      var r = stage.getBoundingClientRect();
      var x = ev.clientX - r.left + 14, y = ev.clientY - r.top + 14;
      if (x + tip.offsetWidth > r.width - 8) x = ev.clientX - r.left - tip.offsetWidth - 10;
      tip.style.left = x + 'px'; tip.style.top = y + 'px';
      renderer.domElement.style.cursor = 'pointer';
    } else {
      tip.style.display = 'none';
      renderer.domElement.style.cursor = '';
    }
  });
  renderer.domElement.addEventListener('pointerleave', function () { tip.style.display = 'none'; });
  renderer.domElement.addEventListener('pointerdown', function (ev) { downPos = [ev.clientX, ev.clientY]; });
  renderer.domElement.addEventListener('pointerup', function (ev) {
    if (!downPos) return;
    var moved = Math.abs(ev.clientX - downPos[0]) + Math.abs(ev.clientY - downPos[1]);
    downPos = null;
    if (moved > 5) return;
    var o = pickAt(ev);
    selectObject(o);
  });
  function absPosOf(ud) {
    if (!ud) return null;
    var eq = ud.kind === 'datum' ? null : eqOf(ud.eqName);
    if (ud.kind === 'mesh') {
      if (!eq || !ud.mesh || !ud.mesh.pos) return null;
      return [eq.offset[0] + ud.mesh.pos[0], eq.offset[1] + ud.mesh.pos[1], eq.offset[2] + ud.mesh.pos[2]];
    }
    if (ud.kind === 'nozzle') {
      var a = ud.nozzle && ud.nozzle.abs_mm;
      return a ? [a[0] / 1000, a[2] / 1000, -a[1] / 1000] : null;
    }
    if (ud.kind === 'datum') return ud.datum && ud.datum.pos ? ud.datum.pos.slice() : null;
    if (ud.kind === 'coarse') {
      var c = ud.coarse && ud.coarse.center;
      return (eq && c) ? [eq.offset[0] + c[0], eq.offset[1] + c[1], eq.offset[2] + c[2]] : (eq ? eq.offset : null);
    }
    return eq ? eq.offset : null;
  }
  function selectObject(o, keepMsg) {
    clearSelection();
    if (o) {
      root.updateMatrixWorld(true); nozzleG.updateMatrixWorld(true); datumG.updateMatrixWorld(true);
      selectionBox = new THREE.BoxHelper(o, 0xff2d55);
      selectionBox.material.depthTest = false;
      selectionBox.renderOrder = 50;
      scene.add(selectionBox);
      var tp = absPosOf(o.userData);
      if (tp) buildSelTriad(tp);
    }
    if (!keepMsg) S.inspMsg = '';
    renderInspector(o ? o.userData : null);
  }
  /* stable description of the current selection, used to restore it after the scene rebuilds */
  function selKeyOf(ud) {
    if (!ud) return null;
    if (ud.kind === 'mesh') {
      var eq = eqOf(ud.eqName);
      return { kind: 'mesh', eq: ud.eqName, part: ud.mesh.part, file: eq ? eq.file : null };
    }
    if (ud.kind === 'nozzle') {
      var eq2 = eqOf(ud.eqName);
      return { kind: 'nozzle', eq: ud.eqName, name: ud.nozzle.name, file: eq2 ? eq2.file : null };
    }
    if (ud.kind === 'datum') return { kind: 'datum', name: ud.datum.name, file: null };
    return null;
  }
  function selectByKey(key, keepMsg) {
    if (!key || !pickables.length) return false;
    var o = null;
    for (var i = 0; i < pickables.length; i++) {
      var u = pickables[i].userData || {};
      if (key.kind === 'mesh' && u.kind === 'mesh' && u.eqName === key.eq && u.mesh && u.mesh.part === key.part) { o = pickables[i]; break; }
      if (key.kind === 'nozzle' && u.kind === 'nozzle' && u.eqName === key.eq && u.nozzle && u.nozzle.name === key.name) { o = pickables[i]; break; }
      if (key.kind === 'datum' && u.kind === 'datum' && u.datum && u.datum.name === key.name) { o = pickables[i]; break; }
    }
    if (!o) return false;
    selectObject(o, keepMsg);
    return true;
  }

  /* ------------------------------------------------------------ inspector */
  function kv(rows) {
    var h = '<dl class="kv">';
    rows.forEach(function (r) {
      if (r[1] === undefined || r[1] === null || r[1] === '') return;
      h += '<dt>' + esc(r[0]) + '</dt><dd' + (r[2] ? ' class="' + r[2] + '"' : '') + '>' + r[1] + '</dd>';
    });
    return h + '</dl>';
  }
  function renderInspector(ud) {
    S.selUd = ud;
    var sid = ud ? JSON.stringify(selKeyOf(ud)) : '';
    if (sid !== S.selId) {            // selection changed: drop pending type choice / notes
      S.selId = sid;
      S.kindPick = null; S.kindWhole = false; S.typeMsg = ''; S.typeApplying = false;
    }
    renderTypeBar();
    var box = $('inspector');
    if (!ud) { box.innerHTML = '<div class="muted">点击三维视图中的设备构件、管口或定位点查看属性；模型类型在左侧“属性类型”里改。</div>'; return; }
    var file = null;
    if (ud.kind !== 'datum') { var eq0 = eqOf(ud.eqName); file = eq0 ? eq0.file : null; }
    if (file && !S.overrides[file] && !S.docs[file]) {
      box.innerHTML = '<div class="muted">读取卡片…</div>';
      getDoc(file).then(function () {
        if (S.selUd === ud) renderInspectorNow(ud);
      }).catch(function (e) {
        if (S.selUd === ud) { S.inspMsg = '读取卡片失败：' + e.message; renderInspectorNow(ud); }
      });
      return;
    }
    renderInspectorNow(ud);
  }
  function renderInspectorNow(ud) {
    var box = $('inspector');
    if (!ud) { renderTypeBar(); box.innerHTML = '<div class="muted">点击三维视图中的设备构件、管口或定位点查看属性；模型类型在左侧“属性类型”里改。</div>'; return; }
    var h = '';
    var eqE = ud.kind === 'datum' ? null : eqOf(ud.eqName);
    var eFile = eqE && eqE.file;
    var doc = eFile ? (S.overrides[eFile] || S.docs[eFile]) : null;
    if (ud.kind === 'mesh') {
      var m = ud.mesh, part = partOf(ud.eqName, m.part), eq = eqOf(ud.eqName);
      var E = m.pos[0] * 1000, N = -m.pos[2] * 1000, U = m.pos[1] * 1000;
      var abs = eq ? [eq.pdms.pos_mm.E + E, eq.pdms.pos_mm.N + N, eq.pdms.pos_mm.U + U] : null;
      var eqKind = eq ? (eq.pdms.kind || 'EQUIPMENT') : 'EQUIPMENT';
      var pKind = eqKind, pOvr = false;
      if (doc) {
        var pEntry = docPartOf(doc, m.part);
        eqKind = cardKindOf(doc);
        pKind = (pEntry && pEntry.kind) || eqKind;
        pOvr = !!(pEntry && pEntry.kind);
      }
      h += '<div class="insp-title"><b>' + esc(m.part) + '</b><span class="tag">' + esc(ud.eqName) + '</span>'
        + '<span class="tag ' + (pKind === 'STRUCTURE' ? 'struct' : 'equip') + '">' + pKind + '</span>'
        + (pOvr ? '<span class="tag ovr" title="该部件单独设置了类型（覆盖整卡默认 ' + esc(eqKind) + '）">单件</span>' : '')
        + (part ? '<span class="lod ' + part.lod + '">' + ({ fine: '精细 fine', coarse: '粗模 coarse', skip: '仅预览' }[part.lod] || part.lod) + '</span>' : '')
        + '</div>';
      if (part) h += '<div class="insp-desc">' + esc(part.desc) + '</div>';
      h += kv([
        ['构件编号', m.code ? '<b>' + esc(m.code) + '</b>' : ''],
        ['截面规格', m.sec ? esc(m.sec) : ''],
        ['图元类型', esc(m.type) + (m.hsec ? ' · H 型钢断面' : '')], ['材质', esc(m.material || '—')],
        ['尺寸', dimsText(m)],
        ['局部坐标 (three, m)', '[' + num(m.pos[0], 3) + ', ' + num(m.pos[1], 3) + ', ' + num(m.pos[2], 3) + ']', 'mono'],
        ['PDMS 局部 (mm)', 'E ' + num(E, 1) + ' / N ' + num(N, 1) + ' / U ' + num(U, 1), 'mono'],
        ['PDMS 绝对 (mm)', abs ? 'E ' + num(abs[0], 1) + ' / N ' + num(abs[1], 1) + ' / U ' + num(abs[2], 1) : '', 'mono']
      ]);
    } else if (ud.kind === 'nozzle') {
      var n = ud.nozzle;
      var nEq = eqOf(n.owner);
      var nKind = nEq ? (nEq.pdms.kind || 'EQUIPMENT') : 'EQUIPMENT';
      h += '<div class="insp-title"><b>' + esc(n.name) + '</b><span class="tag">' + esc(n.owner) + '</span>'
        + (n.tiein ? '<span class="tag tiein">起管管口</span>' : '<span class="tag">NOZZLE</span>')
        + (nEq ? '<span class="tag ' + (nKind === 'STRUCTURE' ? 'struct' : 'equip') + '">' + nKind + '</span>' : '') + '</div>';
      h += '<div class="insp-desc">' + esc(n.desc) + '</div>';
      if (nEq && nEq.nozzle_warnings) {
        nEq.nozzle_warnings.forEach(function (w) {
          if (w.message && w.message.indexOf('nozzle ' + n.name + '.pos_local_m') >= 0) {
            h += '<div class="sl-warn">[' + esc(w.severity || 'WARN') + '][' + esc(w.code) + '] ' + esc(w.message) + '</div>';
          }
        });
      }
      if (doc) h += nozzleSliderHtml(doc, eFile, n.name);
      h += kv([
        ['朝向', esc(n.dir) + (n.dir === '+U' ? '（上）' : n.dir === '-U' ? '（下）' : n.dir === '+N' ? '（北）' : n.dir === '-N' ? '（南）' : n.dir === '+E' ? '（东）' : '（西）')],
        ['连接面坐标 (three, m)', '[' + num(n.pos_local_m[0], 4) + ', ' + num(n.pos_local_m[1], 4) + ', ' + num(n.pos_local_m[2], 4) + ']', 'mono'],
        ['PDMS 绝对 (mm)', 'E ' + num(n.abs_mm[0], 1) + ' / N ' + num(n.abs_mm[1], 1) + ' / U ' + num(n.abs_mm[2], 1), 'mono'],
        ['HEIG / RADI (mm)', num(n.heig, 1) + ' / ' + num(n.radi, 1), 'mono'],
        ['法兰参考', n.flange ? 'Ø' + num(n.flange[0], 1) + ' × ' + num(n.flange[1], 1) + ' mm' : '', 'mono'],
        ['FUNC', esc(n.func || '')],
        ['TEMP / PRES', (n.temp != null || n.pres != null) ? (num(n.temp) + ' ℃ / ' + num(n.pres) + ' MPa') : ''],
        ['用途', esc(n.use || '')], ['规格', esc(n.size || '')],
        ['依据', esc(n.basis || '')], ['备注', esc(n.note || '')]
      ]);
    } else if (ud.kind === 'datum') {
      var d = ud.datum;
      var E2 = d.pos[0] * 1000, N2 = -d.pos[2] * 1000, U2 = d.pos[1] * 1000;
      h += '<div class="insp-title"><b>' + esc(d.name) + '</b><span class="tag">DATUM</span></div>';
      h += '<div class="insp-desc">' + esc(d.desc) + '</div>';
      h += kv([
        ['PDMS 绝对 (mm)', 'E ' + num(E2, 1) + ' / N ' + num(N2, 1) + ' / U ' + num(U2, 1), 'mono'],
        ['three 世界 (m)', '[' + num(d.pos[0], 3) + ', ' + num(d.pos[1], 3) + ', ' + num(d.pos[2], 3) + ']', 'mono']
      ]);
    } else if (ud.kind === 'coarse') {
      var c = ud.coarse;
      h += '<div class="insp-title"><b>' + esc(c.group) + '</b><span class="tag">' + esc(ud.eqName) + '</span><span class="tag warn">PDMS 粗模</span></div>';
      h += '<div class="insp-desc">' + esc(c.desc) + '</div>';
      var rows = [];
      if (c.shape === 'box') {
        rows.push(['形状', 'BOX 长方体']);
        rows.push(['尺寸 (mm)', 'E ' + num(c.size[0] * 1000, 0) + ' × N ' + num(c.size[2] * 1000, 0) + ' × U ' + num(c.size[1] * 1000, 0), 'mono']);
      } else {
        rows.push(['形状', 'CYLINDER 圆柱，轴向 ' + esc(c.axis)]);
        rows.push(['尺寸 (mm)', 'Ø' + num(c.dia * 1000, 0) + ' × HEIG ' + num(c.heig * 1000, 0), 'mono']);
      }
      rows.push(['中心 PDMS 局部 (mm)', 'E ' + num(c.center[0] * 1000, 0) + ' / N ' + num(-c.center[2] * 1000, 0) + ' / U ' + num(c.center[1] * 1000, 0), 'mono']);
      h += kv(rows);
    }
    if (ud.kind !== 'datum') {
      if (doc) {
        h += editModelFieldsHtml(doc, eFile);
        if (ud.kind === 'mesh') h += editPartHtml(doc, eFile, ud);
      } else if (ud.kind === 'mesh' || ud.kind === 'nozzle') {
        h += '<div class="ed-hint">该对象属于外部示意管路，随所属卡片导出，不能在预览里单独改类型。</div>';
      }
    }
    if (S.inspMsg) h += '<div class="ed-note">' + esc(S.inspMsg) + '</div>';
    box.innerHTML = h;
    renderTypeBar();
  }

  /* ------------------------------------------------------------ inline property editing */
  function isAsciiNoQuote(s) {
    if (typeof s !== 'string' || !s) return false;
    for (var i = 0; i < s.length; i++) {
      var c = s.charCodeAt(i);
      if (c < 32 || c > 126 || s.charAt(i) === "'") return false;
    }
    return true;
  }
  function isSpec(s) { return isAsciiNoQuote(s) && s.charAt(0) === '/' && s.length > 1; }
  function isName(s) { return typeof s === 'string' && /^[A-Z0-9_]+$/.test(s); }

  // catalogue specs known to exist in the project (used to suggest a section for inferred members)
  var RHS_LIST = [[350, 350, '/DIN-SPEC/RHS350x350x10'], [300, 300, '/DIN-SPEC/RHS300x300x10'],
                  [50, 50, '/DIN-SPEC/RHS50x50x3.2'], [40, 40, '/DIN-SPEC/RHS40x40x3.2']];
  var IPE_LIST = [[400, '/DIN-SPEC/IPE400'], [300, '/DIN-SPEC/IPE300'],
                  [240, '/DIN-SPEC/IPE240'], [200, '/DIN-SPEC/IPE200']];
  function nearestRhs(w, d) {
    var best = RHS_LIST[0][2], bs = Infinity;
    RHS_LIST.forEach(function (it) { var sc = Math.abs(it[0] - w) + Math.abs(it[1] - d); if (sc < bs) { bs = sc; best = it[2]; } });
    return best;
  }
  function nearestIpe(h) {
    var best = IPE_LIST[0][1], bs = Infinity;
    IPE_LIST.forEach(function (it) { var sc = Math.abs(it[0] - h); if (sc < bs) { bs = sc; best = it[1]; } });
    return best;
  }
  function isIdentRot(R) {
    if (!R || R.length !== 3) return false;
    for (var i = 0; i < 3; i++) for (var j = 0; j < 3; j++) if (Math.abs(R[i][j] - (i === j ? 1 : 0)) > 1e-6) return false;
    return true;
  }
  /* geometry -> default struct rules for a part; mirrors core/export_pdms.py (SCTN / PANEL rules).
     The exporter turns EVERY mesh of a part into SCTN / PANEL, and only accepts axis-aligned Box
     meshes - so one cylinder / rotated box makes the whole part ineligible (mode: skip). */
  function inferStructForPart(part, meshes) {
    var list = meshes || [];
    if (!list.length) return { mode: 'skip' };
    for (var i = 0; i < list.length; i++) {
      if (list[i].type !== 'Box' || !isIdentRot(list[i].rot)) return { mode: 'skip' };
    }
    var byCross = {}, byDepth = {}, nSlab = 0, nCol = 0, nBeam = 0, votes = {}, lastSpec = null;
    list.forEach(function (m) {
      var p = m.params, w = p.w * 1000, h = p.h * 1000, d = p.d * 1000, spec;
      if (h <= 0.5 * Math.min(w, d) + 1e-6) { nSlab++; return; }
      if (h >= w && h >= d) {
        var k1 = Math.round(w) + 'x' + Math.round(d); spec = nearestRhs(w, d); nCol++;
        if (!byCross[k1]) byCross[k1] = spec;
      } else {
        var k2 = String(Math.round(h)); spec = nearestIpe(h); nBeam++;
        if (!byDepth[k2]) byDepth[k2] = spec;
      }
      votes[spec] = (votes[spec] || 0) + 1; lastSpec = spec;
    });
    var st = {}, nStruct = nCol + nBeam;
    if (!nStruct) { st.mode = 'panel'; return st; }
    st.mode = nSlab ? 'auto' : 'sctn';
    st.gtype = (nBeam === 0 && nCol > 0) ? 'COLUMN' : 'BEAM';
    if (Object.keys(byCross).length) st.by_cross = byCross;
    if (Object.keys(byDepth).length) st.by_depth = byDepth;
    var best = lastSpec, bv = -1;
    Object.keys(votes).forEach(function (k) { if (votes[k] > bv) { bv = votes[k]; best = k; } });
    if (best) st.default = best;
    return st;
  }
  function convertCardToStructure(card, file) {
    var eqS = eqSceneOf(file);
    var meshes = eqS ? eqS.meshes : [];
    var res = { sctn: 0, panel: 0, auto: 0, nonBox: [], previewOnly: 0, skipped: 0 };
    (card.parts || []).forEach(function (part) {
      if (part.lod === 'skip' && !(part.struct && part.struct.mode)) { part.struct = { mode: 'skip' }; res.previewOnly++; return; }
      var ms = meshes.filter(function (m) { return m.part === part.id; });
      if (!ms.length) return;
      if (!(part.struct && part.struct.mode)) {
        var st = inferStructForPart(part, ms);
        if (st.mode === 'skip') { part.struct = st; res.nonBox.push(part.id); return; }
        part.struct = st;
      }
      var md = part.struct.mode;
      if (md === 'skip') { res.skipped++; return; }
      if (md === 'panel') res.panel++; else if (md === 'sctn') res.sctn++; else if (md === 'auto') res.auto++;
    });
    return res;
  }
  function eqSceneOf(file) {
    if (!S.scene) return null;
    for (var i = 0; i < S.scene.equipments.length; i++) if (S.scene.equipments[i].file === file) return S.scene.equipments[i];
    return null;
  }
  /* ------------------------------------------------------------ type bar (left) */
  /* selected object -> owning card; a mesh part can override the card default kind.
     PIPING is a disabled placeholder (PIPE / BRANCH export not supported yet). */
  function docPartOf(doc, pid) {
    var out = null;
    if (doc && doc.parts) doc.parts.forEach(function (p) { if (p.id === pid) out = p; });
    return out;
  }
  function cardKindOf(doc) { return (doc && doc.pdms && doc.pdms.kind) || 'EQUIPMENT'; }
  function typeTarget() {
    var ud = S.selUd;
    if (!ud) return { state: 'none' };
    var eq = null;
    if (ud.kind === 'datum') eq = (ud.datum && ud.datum.eq) ? eqOf(ud.datum.eq) : null;
    else if (ud.eqName) eq = eqOf(ud.eqName);
    if (!eq || !eq.file) return { state: 'ext' };
    return { state: 'ok', file: eq.file, eq: eq, mesh: ud.kind === 'mesh' ? ud.mesh.part : null };
  }
  function kindLabel(k) {
    if (k === 'STRUCTURE') return 'STRUCTURE 结构';
    if (k === 'EQUIPMENT') return 'EQUIPMENT 设备';
    return String(k || '—');
  }
  function renderTypeBar() {
    var bar = $('type-bar'); if (!bar) return;
    var t = typeTarget();
    var targetEl = $('type-target'), stateEl = $('type-state'), noteEl = $('type-note'), okBtn = $('btn-kind-ok');
    var wholeEl = $('kind-whole'), scopeEl = $('type-scope'), scopeTextEl = $('type-scope-text');
    var btns = bar.querySelectorAll('.type-seg .seg-btn');
    var doc = t.state === 'ok' ? (S.overrides[t.file] || S.docs[t.file]) : null;
    var part = (t.state === 'ok' && doc && t.mesh) ? docPartOf(doc, t.mesh) : null;
    var isMesh = !!(t.state === 'ok' && t.mesh);
    var unlisted = isMesh && !!doc && !part;
    var canEdit = t.state === 'ok' && !!doc && !unlisted;
    var wholeMode = canEdit ? (!isMesh || !!S.kindWhole) : false;
    var pick = S.kindPick;
    if (pick && (t.state !== 'ok' || pick.file !== t.file || pick.id !== S.selId)) pick = S.kindPick = null;
    if (pick && canEdit) {            // scope may have changed via the checkbox
      var pw = wholeMode, pp = pw ? null : part.id;
      if (pick.whole !== pw || (pick.pid || null) !== pp) { pick.whole = pw; pick.pid = pp; }
    }
    var cardKind = doc ? cardKindOf(doc) : null;
    var cur = null;
    if (canEdit) cur = wholeMode ? cardKind : (part.kind || cardKind);
    if (pick && cur === pick.kind) pick = S.kindPick = null;
    bar.classList.toggle('is-disabled', !canEdit);
    Array.prototype.forEach.call(btns, function (b) {
      var k = b.getAttribute('data-kind');
      if (k === 'PIPING') { b.disabled = true; b.className = 'seg-btn'; return; }
      b.disabled = !canEdit;
      b.className = 'seg-btn' + (cur === k ? ' on' : '') + (pick && pick.kind === k ? ' pick' : '');
    });
    okBtn.disabled = !(canEdit && pick);
    // scope checkbox: a mesh part can opt into whole-card; nozzle / datum / coarse are card-scope only
    wholeEl.disabled = !(canEdit && isMesh);
    wholeEl.checked = canEdit && (!isMesh || !!S.kindWhole);
    scopeEl.className = 'type-scope' + (canEdit && !isMesh ? ' is-forced' : '');
    scopeTextEl.textContent = (canEdit && !isMesh)
      ? '管口 / 定位点 / 粗模随整张模型导出，无独立类型'
      : '改整张模型（不勾选：仅改选中的部件）';
    // header: exactly what the change targets
    if (t.state === 'none') { targetEl.textContent = '未选中实体'; targetEl.title = ''; }
    else if (t.state === 'ext') { targetEl.textContent = '外部示意管路 · 不可改类型'; targetEl.title = ''; }
    else if (unlisted) { targetEl.textContent = '针对：部件 ' + t.mesh + ' · 仅预览'; targetEl.title = t.file; }
    else {
      var nm = (doc && doc.equipment && doc.equipment.name) || (t.eq.equipment && t.eq.equipment.name) || t.file;
      var fid = t.file.replace(/\.json$/, '');
      if (isMesh && !wholeMode) targetEl.textContent = '针对：部件 ' + t.mesh + ' · ' + fid;
      else targetEl.textContent = '针对：整张模型 ' + nm + ' · ' + fid;
      targetEl.title = t.file;
    }
    // state line
    var stateText;
    if (t.state === 'none') stateText = '未选中实体：先在 3D 视图中点选构件 / 管口 / 定位点。';
    else if (t.state === 'ext') stateText = '所选对象属于外部示意管路，不跟随参数卡类型。';
    else if (!doc) stateText = (S.typeErr[t.file] ? '卡片读取失败，无法修改类型。' : '读取卡片…');
    else if (unlisted) stateText = '该图元仅用于预览、不在卡片 parts 中，不能改类型。';
    else {
      var curDesc = wholeMode
        ? kindLabel(cur) + (isMesh ? '（整张模型）' : '（整卡默认）')
        : kindLabel(cur) + '（仅此部件，' + (part.kind ? '单独设置' : '继承整卡 ' + cardKind) + '）';
      if (pick) {
        stateText = '当前：' + curDesc + ' → 待确认：' + kindLabel(pick.kind)
          + (wholeMode ? '（整张模型，点“确定”生效）' : '（仅此部件，点“确定”生效）');
      } else stateText = '当前：' + curDesc + '；改选后点“确定”才会生效。';
    }
    stateEl.textContent = stateText;
    stateEl.className = 'type-state' + (pick ? ' pending' : '');
    noteEl.textContent = S.typeMsg || '';
    noteEl.style.display = S.typeMsg ? '' : 'none';
    noteEl.className = 'type-note' + (/未生效|失败|无法/.test(S.typeMsg || '') ? ' bad' : '');
    // card doc not cached yet: load once, then repaint
    if (t.state === 'ok' && !doc && !S.typeFetching[t.file] && !S.typeErr[t.file]) {
      S.typeFetching[t.file] = true;
      getDoc(t.file).then(function () {
        delete S.typeFetching[t.file]; delete S.typeErr[t.file];
        renderTypeBar();
      }).catch(function (e) {
        delete S.typeFetching[t.file]; S.typeErr[t.file] = true;
        S.typeMsg = '读取卡片失败：' + e.message;
        renderTypeBar();
      });
    }
  }
  function onTypePick(kind) {
    var t = typeTarget();
    if (t.state !== 'ok') return;
    var doc = S.overrides[t.file] || S.docs[t.file];
    if (!doc) return;
    var part = t.mesh ? docPartOf(doc, t.mesh) : null;
    if (t.mesh && !part) return;
    var wholeMode = !t.mesh || !!S.kindWhole;
    var cardKind = cardKindOf(doc);
    var cur = wholeMode ? cardKind : (part.kind || cardKind);
    S.typeMsg = '';
    if (kind === cur || (S.kindPick && S.kindPick.kind === kind)) S.kindPick = null;  // click again = cancel pending
    else S.kindPick = { file: t.file, kind: kind, id: S.selId, whole: wholeMode, pid: wholeMode ? null : part.id };
    renderTypeBar();
  }
  function onKindConfirm() {
    var t = typeTarget();
    if (t.state !== 'ok' || !S.kindPick || S.kindPick.file !== t.file) { S.kindPick = null; renderTypeBar(); return; }
    var pick = S.kindPick;
    S.kindPick = null;
    if (pick.whole) applyKind(t.file, pick.kind);
    else applyPartKind(t.file, pick.pid, pick.kind);
  }
  /* ------------------------------------------------------------ nozzle quick-tune sliders (M2 D) */
  function fmtNum(v, d) {
    if (v == null || !isFinite(v)) return '';
    var s = Number(v).toFixed(d == null ? 1 : d);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }
  function nozzleFromDoc(doc, name) {
    var out = null;
    ((doc && doc.nozzles) || []).forEach(function (x) { if (x.name === name) out = x; });
    return out;
  }
  function nozzleDocVals(nz) {
    return { pos: (nz.pos_local_m || [0, 0, 0]).slice(), heig: Number(nz.heig) || 0, radi: Number(nz.radi) || 0, flange: nz.flange };
  }
  /* slider section of the inspector for one card nozzle (never for tie-in nozzles: doc is null there) */
  function nozzleSliderHtml(doc, file, name) {
    var nz = nozzleFromDoc(doc, name);
    if (!nz) return '';
    var pos = nz.pos_local_m || [0, 0, 0];
    var E = pos[0] * 1000, N = -pos[2] * 1000, U = pos[1] * 1000;
    var r = Math.sqrt(E * E + N * N);
    var az = (Math.atan2(N, E) * 180 / Math.PI + 360) % 360;
    var heig = Number(nz.heig) || 0, od = 2 * (Number(nz.radi) || 0);
    var hasFl = Array.isArray(nz.flange) && isFinite(nz.flange[0]);
    var fod = hasFl ? Number(nz.flange[0]) : 0;
    var F = ' data-file="' + esc(file) + '" data-nozzle="' + esc(name) + '"';
    function row(field, lab, title, val, min, max, step, unit, dis) {
      var v = fmtNum(val, 1);
      var dv = dis ? ' disabled' : '';
      var tt = title ? ' title="' + esc(title) + '"' : '';
      return '<div class="sl-row"><span class="sl-lab"' + tt + '>' + esc(lab) + '</span>'
        + '<input type="range" class="sl-range" data-slider="' + field + '"' + F + ' min="' + min + '" max="' + max + '" step="' + step + '" value="' + v + '"' + dv + '>'
        + '<span class="sl-val"><input type="number" class="sl-num" data-slnum="' + field + '"' + F + ' step="' + step + '" value="' + v + '"' + dv + '><i>' + esc(unit) + '</i></span></div>';
    }
    function alignedMin(base, lo0, step) {     // largest base - k*step that is still >= lo0 (keeps base on a valid step)
      var k = Math.max(0, Math.floor((base - lo0) / step));
      var mn = base - k * step;
      if (mn < lo0) mn = lo0;
      return Math.round(mn * 10000) / 10000;
    }
    function alignedMax(base, want, step) {
      return Math.round((base + Math.ceil((want - base) / step) * step) * 10000) / 10000;
    }
    var h = '<div class="ed-sec sl-sec"><div class="ed-title">快速调节 <small>管口 ' + esc(name) + '</small></div>';
    h += row('azimuth', '方位角', '绕设备竖轴（设备本地原点）旋转管口位置：0°=+E，90°=+N，180°=-E，270°=-N；半径与标高不变',
             Math.round(az) % 360, 0, 360, 1, '°', r * 1000 < 1);
    h += row('u', '标高 U', '管口法兰面中心的 U 标高（设备局部，mm）', U, U - 2000, U + 2000, 5, 'mm', false);
    h += row('heig', '伸出 HEIG', '管口从露出面到法兰面的长度 HEIG（mm，必须 > 0）', heig,
             alignedMin(heig, 1, 5), heig + 2000, 5, 'mm', false);
    var odMax = alignedMax(od, Math.max(od * 2, od + 300), 5);
    h += row('od', '接管 OD', '接管外径 OD = 2×RADI（mm，必须 > 0）', od, alignedMin(od, 5, 5), odMax, 5, 'mm', false);
    if (hasFl) {
      var fMax = alignedMax(fod, Math.max(fod * 2, fod + 600), 5);
      h += row('fod', '法兰 OD', '法兰外径 flange[0]（mm，仅参考字段，不导出）', fod, alignedMin(fod, 5, 5), fMax, 5, 'mm', false);
    } else {
      h += '<div class="sl-row is-off"><span class="sl-lab">法兰 OD</span><span class="sl-off">flange 为 null，无此项</span></div>';
    }
    h += '<div class="sl-live" id="sl-live" style="display:none"></div>';
    h += '<div class="ed-hint">拖动即时预览（本地、不发请求），松手后由服务端校验并提交为“已改”；非法值自动回滚并显示规则码。'
      + '方位角 0°=+E、90°=+N（绕设备竖轴）；单位 mm。右侧数字框可精确输入。</div></div>';
    return h;
  }
  function editModelFieldsHtml(doc, file) {
    var pd = doc.pdms || {}, p = pd.pos_mm || {};
    var kind = pd.kind || 'EQUIPMENT';
    var nOvr = (doc.parts || []).filter(function (x) { return !!x.kind; }).length;
    var h = '<div class="ed-sec"><div class="ed-title">模型属性 <small>' + esc(file.replace(/\.json$/, '')) + '</small></div>';
    h += '<div class="ed-type ro"><span class="ed-lab">PDMS 类型（整卡默认·只读）</span>'
      + '<span class="tag ' + (kind === 'STRUCTURE' ? 'struct' : 'equip') + '">' + esc(kindLabel(kind)) + '</span>'
      + '<span class="ed-ro">在左侧“属性类型”里改</span></div>';
    h += '<div class="ed-hint">' + (kind === 'STRUCTURE'
      ? '整卡默认导出为 <b>ZONE → STRU → FRMW → SCTN / PANEL</b>（结构蓝白色）；NOZZLE 不导出，DATUM 仍导出。'
      : '整卡默认导出为 <b>NEW EQUIPMENT</b> + SUBEQUIPMENT / BOX / CYLINDER（设备橙色）。')
      + (nOvr ? ' 另有 <b>' + nOvr + '</b> 个部件单独设置了类型（标题标“单件”）。' : '')
      + '<br>左侧“属性类型”默认只改选中的部件；要改整张模型需勾选“改整张模型”。</div>';
    h += '<div class="ed-grid">';
    h += '<label><span>设备 / 构件名 EQUIPMENT</span><input data-edit="model.equipment" data-file="' + esc(file) + '" value="' + esc(pd.equipment || '') + '" spellcheck="false"></label>';
    h += '<label><span>位号 TAG</span><input data-edit="model.tag" data-file="' + esc(file) + '" value="' + esc(pd.tag || '') + '" spellcheck="false"></label>';
    h += '<label><span>区域 ZONE</span><input data-edit="model.zone" data-file="' + esc(file) + '" value="' + esc(pd.zone || '') + '" spellcheck="false"></label>';
    h += '<label><span>区域功能 ZONE FUNC</span><input data-edit="model.zone_func" data-file="' + esc(file) + '" value="' + esc(pd.zone_func || '') + '" placeholder="默认按类型" spellcheck="false"></label>';
    h += '</div>';
    h += '<div class="ed-sub">位置 POS (mm)</div><div class="ed-grid tri">';
    ['E', 'N', 'U'].forEach(function (ax) {
      h += '<label><span>' + ax + '</span><input type="number" step="0.1" data-edit="model.pos.' + ax + '" data-file="' + esc(file) + '" value="' + esc(p[ax] == null ? '' : p[ax]) + '"></label>';
    });
    h += '</div></div>';
    return h;
  }
  function editPartHtml(doc, file, ud) {
    var pid = ud.mesh.part, part = null;
    (doc.parts || []).forEach(function (p) { if (p.id === pid) part = p; });
    var h = '<div class="ed-sec"><div class="ed-title">部件属性 <small>' + esc(pid) + '</small></div>';
    if (!part) { h += '<div class="muted">该部件不在卡片 parts 中（仅预览几何，不导出）。</div></div>'; return h; }
    var cardKind = doc.pdms.kind || 'EQUIPMENT';
    var kind = part.kind || cardKind;         // effective kind of this part
    var F = ' data-file="' + esc(file) + '"';
    if (kind === 'STRUCTURE') {
      if (cardKind !== 'STRUCTURE') {
        h += '<div class="ed-hint">此部件单独设为 <b>STRUCTURE</b>（整卡默认 ' + esc(cardKind) + '），导出为独立 <b>STRU /' + esc((doc.pdms.equipment || '') + '_ST') + '</b> 下的 FRMW / SCTN / PANEL。</div>';
      } else if (part.kind) {
        h += '<div class="ed-hint">此部件单独标记为 <b>STRUCTURE</b>（与整卡默认一致）。</div>';
      }
      var st = part.struct || null;
      var mode = st ? (st.mode || 'auto') : '';
      var modes = [['', '— 不导出 —'], ['auto', 'auto 自动：薄板→PANEL，杆件→SCTN'], ['panel', 'panel 钢板 PANEL'], ['sctn', 'sctn 型钢 SCTN'], ['skip', 'skip 不导出']];
      h += '<div class="ed-grid">';
      h += '<label><span>结构导出方式 struct.mode</span><select data-edit="part.struct_mode"' + F + '>' + modes.map(function (o) {
        return '<option value="' + esc(o[0]) + '"' + (o[0] === mode ? ' selected' : '') + '>' + esc(o[1]) + '</option>';
      }).join('') + '</select></label>';
      var gOn = !!(st && mode !== 'skip' && mode !== 'panel');
      h += '<label><span>构件类型 GTYP</span><select data-edit="part.struct_gtype"' + F + (gOn ? '' : ' disabled') + '>' + ['', 'BEAM', 'COLUMN'].map(function (g) {
        return '<option value="' + g + '"' + (((st && st.gtype) || '') === g ? ' selected' : '') + '>' + (g || '默认（BEAM）') + '</option>';
      }).join('') + '</select></label>';
      h += '</div>';
      h += '<div class="ed-sub">型钢规格映射 <small>SPCOMPONENT 规范名，须在 PDMS 项目库中存在</small></div>';
      h += '<div class="ed-grid"><label class="wide"><span>兜底规格 default</span><input data-edit="part.struct_default"' + F + ' list="dl-specs" value="' + esc((st && st.default) || '') + '" placeholder="例 /DIN-SPEC/IPE300" spellcheck="false"></label></div>';
      var rows = [], bc = (st && st.by_cross) || {}, bd = (st && st.by_depth) || {};
      Object.keys(bc).forEach(function (k) { rows.push(['by_cross', '竖杆截面 ' + k, k, bc[k]]); });
      Object.keys(bd).forEach(function (k) { rows.push(['by_depth', '水平梁高 ' + k, k, bd[k]]); });
      if (rows.length) {
        h += '<div class="ed-grid">';
        rows.forEach(function (r) {
          h += '<label><span>' + esc(r[1]) + '</span><input data-edit="part.' + r[0] + '.' + esc(r[2]) + '"' + F + ' list="dl-specs" value="' + esc(r[3]) + '" spellcheck="false"></label>';
        });
        h += '</div>';
      } else {
        h += '<div class="ed-hint">暂无规格映射：auto / sctn 会按几何尺寸自动推断，或填兜底规格。</div>';
      }
      h += '<datalist id="dl-specs">' + RHS_LIST.concat(IPE_LIST).map(function (it) { return '<option value="' + esc(it[it.length - 1]) + '"></option>'; }).join('') + '</datalist>';
      h += '<div class="ed-hint">auto：薄板（厚度 ≤ 0.5×短边）→ PANEL；竖向杆件按 <b>宽×深</b> 查 by_cross，水平杆件按 <b>梁高</b> 查 by_depth，查不到用 default；含圆柱 / 旋转图元的部件无法成为 SCTN/PANEL，请设为 skip。</div>';
    } else {
      if (cardKind === 'STRUCTURE') {
        h += '<div class="ed-hint">此部件单独设为 <b>EQUIPMENT</b>（整卡默认 STRUCTURE），导出为独立设备 <b>' + esc((doc.pdms.equipment || '') + '_' + pid) + '</b> 下的 BOX 图元（橙色）；其余部件仍按结构导出。</div>';
      } else {
        var lods = [['coarse', 'coarse 粗模：按 coarse_group 合并为一个粗模图元'], ['fine', 'fine 精细：逐个图元导出'], ['skip', 'skip 仅预览：不导出']];
        h += '<div class="ed-grid"><label class="wide"><span>部件导出 LOD</span><select data-edit="part.lod"' + F + '>' + lods.map(function (o) {
          return '<option value="' + o[0] + '"' + (part.lod === o[0] ? ' selected' : '') + '>' + esc(o[1]) + '</option>';
        }).join('') + '</select></label></div>';
        h += '<div class="ed-hint">coarse 部件按粗模组 <b>' + esc(part.coarse_group || 'BODY') + '</b> 合并导出；在左侧“属性类型”选中本部件可单独设为 STRUCTURE，勾选“改整张模型”则改整卡。</div>';
      }
    }
    h += '</div>';
    return h;
  }
  function getDoc(file) {
    if (S.overrides[file]) return Promise.resolve(S.overrides[file]);
    if (S.docs[file]) return Promise.resolve(S.docs[file]);
    return apiGet('/api/card?file=' + encodeURIComponent(file)).then(function (res) {
      if (!res.ok) throw new Error((res.errors || ['无法读取卡片']).join('；'));
      if (!S.docs[file]) S.docs[file] = res.card;
      if (!S.base[file]) S.base[file] = cleanClone(res.card);
      return S.docs[file];
    });
  }
  /* stable JSON text (object keys sorted) so formatting / key order edits don't count as a change */
  function canon(v) {
    if (v === undefined) return 'null';
    if (v === null || typeof v !== 'object') return JSON.stringify(v);
    if (Array.isArray(v)) return '[' + v.map(canon).join(',') + ']';
    return '{' + Object.keys(v).sort().map(function (k) { return JSON.stringify(k) + ':' + canon(v[k]); }).join(',') + '}';
  }
  function cleanClone(o) { return JSON.parse(JSON.stringify(o)); }
  function sameAsBase(file, obj) {
    return !!(S.base[file] && canon(S.base[file]) === canon(obj));
  }
  /* left editor buttons: disabled when no card is selected at all (nothing to preview / save into) */
  function updateEditorButtons() {
    var apply = $('btn-apply'), save = $('btn-save'), rev = $('btn-revert');
    if (!apply || !save || !rev) return;
    var hasActive = !!S.active, anySel = S.selected.length > 0;
    var hint = hasActive && !anySel ? '未勾选任何参数卡：先在左侧勾选要参与预览 / 导出的卡' : '';
    apply.disabled = !hasActive || !anySel;
    save.disabled = !hasActive || !anySel;
    rev.disabled = !hasActive || !S.overrides[S.active];
    apply.title = hint;
    save.title = hint;
    rev.title = (!anySel && hasActive) ? hint : (S.overrides[S.active] ? '放弃未保存修改并重新读取 cards/' + S.active : '');
  }
  function editFail(msg) {
    S.inspMsg = msg;
    if (S.selUd) renderInspectorNow(S.selUd);
  }
  function commitCard(file, card, msg, selKey) {
    var reverted = sameAsBase(file, card);   // edit brought the card back to its on-disk content
    if (reverted) {
      delete S.overrides[file];
      S.docs[file] = cleanClone(S.base[file]);
    } else {
      S.overrides[file] = card;
      S.docs[file] = card;
    }
    S.inspMsg = msg || '';
    S.pendingSel = selKey || selKeyOf(S.selUd);
    S.pendingKeepMsg = true;
    renderCards();     // keeps the “已改” flag in the left card list in sync
    if (reverted) {
      S.typeMsg = (msg || '修改已撤回') + '（与 cards/' + file + ' 一致，未标记为“已改”）';
      if (S.active === file) showCardEditor(S.docs[file], '', esc((msg || '') + '（与已保存的 cards/' + file + ' 一致，不需要保存）'));
    } else if (S.active === file) {
      showCardEditor(card, 'warn', esc(msg || '已修改（尚未保存到 cards/）'));
    }
    refreshScene();
  }
  function ensurePartStruct(part, file) {
    if (part.struct && typeof part.struct === 'object' && part.struct.mode) return part.struct;
    var eq = eqSceneOf(file);
    var ms = eq ? eq.meshes.filter(function (m) { return m.part === part.id; }) : [];
    part.struct = inferStructForPart(part, ms);
    if (part.struct.mode === 'skip' && ms.length) part.struct.mode = 'auto';
    return part.struct;
  }
  function applyKind(file, kind) {
    if (!file) return;
    var sk = selKeyOf(S.selUd);
    getDoc(file).then(function (card) {
      var cur = (card.pdms && card.pdms.kind) || 'EQUIPMENT';
      if (cur === kind) { renderTypeBar(); return; }
      // whole-card change: uniform kind, drop per-part overrides
      (card.parts || []).forEach(function (p) { if ('kind' in p) delete p.kind; });
      var msg;
      if (kind === 'STRUCTURE') {
        var r = convertCardToStructure(card, file);
        card.pdms.kind = 'STRUCTURE';
        var bits = [];
        if (r.sctn) bits.push(r.sctn + ' 个型钢 SCTN 部件');
        if (r.panel) bits.push(r.panel + ' 个钢板 PANEL 部件');
        if (r.auto) bits.push(r.auto + ' 个自动 auto 部件');
        msg = '整张模型已切为 STRUCTURE：' + (bits.length ? bits.join('、') : '没有可转为结构构件的部件');
        if (r.nonBox.length) msg += '；' + r.nonBox.length + ' 个部件含圆柱/旋转/非 Box 图元，不导出（' + r.nonBox.slice(0, 4).join('、') + (r.nonBox.length > 4 ? ' 等' : '') + '）';
        if (r.previewOnly) msg += '；' + r.previewOnly + ' 个仅预览部件保持不导出';
        if (r.skipped) msg += '；' + r.skipped + ' 个部件按规则不导出';
        if (!r.sctn && !r.panel && !r.auto) msg += '；当前没有可导出的结构构件，可切回 EQUIPMENT 或在卡片 JSON 里调整';
        msg += '。';
      } else {
        card.pdms.kind = 'EQUIPMENT';
        msg = '整张模型已切为 EQUIPMENT：按设备层级导出（橙色）；部件 struct 规则保留但暂不生效。';
      }
      S.typeMsg = msg + '（仅预览生效、未保存到 cards/；点“保存到文件”写回）';
      S.typeApplying = true;
      commitCard(file, card, msg + '（未保存，点左侧“保存到文件”写回）', sk);
      renderTypeBar();
    }).catch(function (e) {
      S.typeMsg = '切换失败：' + e.message;
      renderTypeBar();
      editFail('切换失败：' + e.message);
    });
  }
  /* change only the selected part: parts[].kind overrides the card default pdms.kind */
  function applyPartKind(file, pid, kind) {
    if (!file || !pid) return;
    var sk = selKeyOf(S.selUd);
    getDoc(file).then(function (card) {
      var part = docPartOf(card, pid);
      if (!part) { S.typeMsg = '部件 ' + pid + ' 不在卡片 parts 中，不能改类型'; renderTypeBar(); return; }
      var cardKind = cardKindOf(card);
      var cur = part.kind || cardKind;
      if (cur === kind) { renderTypeBar(); return; }
      var msg;
      if (kind === cardKind) {
        delete part.kind;              // back to inheriting the card default
        msg = '部件 ' + pid + ' 已恢复为整卡默认 ' + cardKind;
      } else if (kind === 'STRUCTURE') {
        var eqS = eqSceneOf(file);
        var ms = eqS ? eqS.meshes.filter(function (m) { return m.part === pid; }) : [];
        if (!ms.length) { S.typeMsg = '部件 ' + pid + ' 没有几何图元，不能设为 STRUCTURE'; renderTypeBar(); return; }
        var st = (part.struct && part.struct.mode && part.struct.mode !== 'skip') ? part.struct : inferStructForPart(part, ms);
        if (!st || st.mode === 'skip') {
          S.typeMsg = '部件 ' + pid + ' 含圆柱 / 旋转 / 非 Box 图元，无法按 STRUCTURE（SCTN / PANEL）导出';
          renderTypeBar();
          return;
        }
        part.struct = st;
        part.kind = 'STRUCTURE';
        msg = '部件 ' + pid + ' 已单独设为 STRUCTURE（仅此部件按 SCTN / PANEL 导出）';
      } else {
        part.kind = 'EQUIPMENT';       // keep existing struct rules for switching back
        msg = '部件 ' + pid + ' 已单独设为 EQUIPMENT（仅此部件按设备 BOX 导出，其余部件不受影响）';
      }
      S.typeMsg = msg + '（仅预览生效、未保存到 cards/；点“保存到文件”写回）';
      S.typeApplying = true;
      commitCard(file, card, msg + '（未保存，点左侧“保存到文件”写回）', sk);
      renderTypeBar();
    }).catch(function (e) {
      S.typeMsg = '切换失败：' + e.message;
      renderTypeBar();
      editFail('切换失败：' + e.message);
    });
  }
  function onInspectorEdit(file, path, value) {
    if (!file) return;
    var parts = path.split('.');
    var selKey = selKeyOf(S.selUd);
    getDoc(file).then(function (card) {
      var pd = card.pdms, msg = '';
      if (parts[0] === 'model') {
        var f = parts[1];
        if (f === 'equipment' || f === 'tag' || f === 'zone') {
          var v = String(value || '').trim().toUpperCase();
          if (!isName(v)) { editFail('输入无效：' + f.toUpperCase() + ' 只能是英文大写字母 / 数字 / 下划线（[A-Z0-9_]+）'); return; }
          if (f === 'equipment') {
            if (v === pd.equipment) return;
            pd.equipment = v;
            if (selKey) selKey.eq = v;
            msg = '设备名已改为 ' + v;
          } else {
            if (v === pd[f]) return;
            pd[f] = v;
            msg = f.toUpperCase() + ' 已改为 ' + v;
            if (f === 'zone' && !pd.zone_func) msg += '（未设区域功能：结构默认 Steelwork - General，设备默认 Equipment - above grade）';
          }
        } else if (f === 'zone_func') {
          var v2 = String(value || '').trim();
          if (!v2) { if (!('zone_func' in pd)) return; delete pd.zone_func; msg = '已清除 ZONE FUNC（按类型默认区域功能导出）'; }
          else if (!isAsciiNoQuote(v2)) { editFail('输入无效：ZONE FUNC 只允许可打印 ASCII、不能含单引号'); return; }
          else { if (pd.zone_func === v2) return; pd.zone_func = v2; msg = 'ZONE FUNC 已改为 ' + v2; }
        } else if (f === 'pos') {
          var ax = parts[2], n = Number(value);
          if (['E', 'N', 'U'].indexOf(ax) < 0 || value === '' || !isFinite(n)) { editFail('输入无效：位置必须是数字（mm）'); return; }
          if (pd.pos_mm[ax] === n) return;
          pd.pos_mm[ax] = n; msg = '位置 ' + ax + ' 已改为 ' + n + ' mm';
        }
      } else if (parts[0] === 'part') {
        var pid = S.selUd && S.selUd.kind === 'mesh' ? S.selUd.mesh.part : null;
        var part = null;
        (card.parts || []).forEach(function (p) { if (p.id === pid) part = p; });
        if (!part) { editFail('该部件不在卡片 parts 中，不能编辑'); return; }
        var pf = parts[1];
        if (pf === 'lod') {
          if (part.lod === value) return;
          part.lod = value;
          if (value === 'coarse' && !part.coarse_group && card.lod && card.lod.coarse_groups && card.lod.coarse_groups.BODY) part.coarse_group = 'BODY';
          msg = '部件 ' + pid + ' 的 LOD 已改为 ' + value;
        } else if (pf === 'struct_mode') {
          if (!value) { if (!part.struct) return; delete part.struct; msg = '部件 ' + pid + ' 不再按结构构件导出'; }
          else {
            var stm = ensurePartStruct(part, file);
            if (stm.mode === value) return;
            stm.mode = value; msg = '部件 ' + pid + ' 结构导出方式改为 ' + value;
          }
        } else if (pf === 'struct_gtype') {
          var stg = ensurePartStruct(part, file);
          if (!value) { if (!('gtype' in stg)) return; delete stg.gtype; msg = '部件 ' + pid + ' 的 GTYP 恢复默认（BEAM）'; }
          else { if (stg.gtype === value) return; stg.gtype = value; msg = '部件 ' + pid + ' 的 GTYP 改为 ' + value; }
        } else if (pf === 'struct_default') {
          var st = part.struct;
          if (!st || !st.mode) { editFail('请先把结构导出方式设为 auto / sctn / panel，再改规格'); return; }
          var v3 = String(value || '').trim();
          if (!v3) { if (!('default' in st)) return; delete st.default; msg = '已清除部件 ' + pid + ' 的兜底规格'; }
          else if (!isSpec(v3)) { editFail('输入无效：规格必须是以 / 开头的规范名，例如 /DIN-SPEC/IPE300（纯 ASCII、无单引号）'); return; }
          else { if (st.default === v3) return; st.default = v3; msg = '兜底规格改为 ' + v3; }
        } else if (pf === 'by_cross' || pf === 'by_depth') {
          var st2 = part.struct;
          if (!st2 || !st2.mode) { editFail('请先把结构导出方式设为 auto / sctn，再改规格映射'); return; }
          var key = parts.slice(2).join('.'), v4 = String(value || '').trim();
          var mp = st2[pf] || {};
          if (!v4) {
            if (!(key in mp)) return;
            delete mp[key];
            if (Object.keys(mp).length) st2[pf] = mp; else delete st2[pf];
            msg = '已删除 ' + key + ' 的规格映射';
          } else if (!isSpec(v4)) { editFail('输入无效：规格必须是以 / 开头的规范名，例如 /DIN-SPEC/IPE300（纯 ASCII、无单引号）'); return; }
          else {
            if (mp[key] === v4) return;
            mp[key] = v4; st2[pf] = mp; msg = key + ' 规格改为 ' + v4;
          }
        }
      }
      if (!msg) return;
      commitCard(file, card, msg + '（未同步到卡片文本 / 未保存，点“保存到文件”写回）', selKey);
    }).catch(function (e) { editFail('修改失败：' + e.message); });
  }

  /* ------------------------------------------------------------ nozzle sliders: live preview + commit */
  function readNozzleControls() {
    var o = {}, box = $('inspector');
    if (!box) return o;
    Array.prototype.forEach.call(box.querySelectorAll('[data-slider],[data-slnum]'), function (el) {
      var f = el.getAttribute('data-slider') || el.getAttribute('data-slnum');
      var v = Number(el.value);
      if (f && isFinite(v)) o[f] = v;
    });
    return o;
  }
  function previewNozzleControls() {
    var ud = S.selUd;
    if (!ud || ud.kind !== 'nozzle') return;
    var rec = nozzleVisuals[ud.nozzle.name];
    if (!rec) return;
    var c = readNozzleControls(), base = rec.n.pos_local_m;
    var r = Math.sqrt(base[0] * base[0] + base[2] * base[2]);
    var az = c.azimuth == null ? (Math.atan2(-base[2], base[0]) * 180 / Math.PI + 360) % 360 : c.azimuth;
    var th = az * Math.PI / 180;
    var E = r * Math.cos(th), N = r * Math.sin(th);
    var u = c.u == null ? base[1] : c.u / 1000;
    var v = { pos: [E, u, -N], heig: c.heig == null ? rec.n.heig : c.heig, radi: c.od == null ? rec.n.radi : c.od / 2, flange: rec.n.flange };
    applyNozzleLocal(ud.nozzle.name, v);
    var live = $('sl-live');
    if (live) {
      live.style.display = 'block';
      live.textContent = '临时：方位角 ' + num(az, 1) + '° · 标高 U ' + num(u * 1000, 1) + ' mm · HEIG ' + num(v.heig, 1)
        + ' mm · 接管 OD ' + num(v.radi * 2, 1) + ' mm' + (c.fod != null ? ' · 法兰 OD ' + num(c.fod, 1) + ' mm' : '') + '（未提交）';
    }
  }
  function q4(v) { return Math.round(v * 10000) / 10000; }
  function commitNozzleField(file, name, field, value) {
    if (!file || !name) return;
    var selKey = selKeyOf(S.selUd);
    getDoc(file).then(function (card) {
      var prevOv = S.overrides[file] ? cleanClone(S.overrides[file]) : null;
      var prevDoc = S.docs[file] ? cleanClone(S.docs[file]) : null;
      var cand = cleanClone(card);
      var nz = nozzleFromDoc(cand, name);
      if (!nz) { editFail('修改失败：卡片里找不到管口 ' + name); return; }
      var before = canon(cand), msg = '', err = '';
      if (field === 'azimuth') {
        var rr = Math.sqrt(nz.pos_local_m[0] * nz.pos_local_m[0] + nz.pos_local_m[2] * nz.pos_local_m[2]);
        if (rr * 1000 < 1) err = '该管口在设备竖轴（原点）上，方位角不起作用';
        else {
          var th = value * Math.PI / 180;
          nz.pos_local_m[0] = q4(rr * Math.cos(th));
          nz.pos_local_m[2] = q4(-rr * Math.sin(th));
          msg = '管口 ' + name + ' 方位角改为 ' + num(value, 1) + '°';
        }
      } else if (field === 'u') {
        nz.pos_local_m[1] = q4(value / 1000);
        msg = '管口 ' + name + ' 标高 U 改为 ' + num(value, 1) + ' mm';
      } else if (field === 'heig') {
        nz.heig = value;
        msg = '管口 ' + name + ' 伸出 HEIG 改为 ' + num(value, 1) + ' mm';
      } else if (field === 'od') {
        nz.radi = Math.round((value / 2) * 100) / 100;
        msg = '管口 ' + name + ' 接管 OD 改为 ' + num(value, 1) + ' mm（RADI ' + num(nz.radi, 2) + '）';
      } else if (field === 'fod') {
        if (!Array.isArray(nz.flange)) { editFail('修改失败：该管口没有 flange（null），不能改法兰 OD'); return; }
        nz.flange[0] = value;
        msg = '管口 ' + name + ' 法兰 OD 改为 ' + num(value, 1) + ' mm';
      } else return;
      if (err) {
        var old = nozzleFromDoc(card, name); if (old) applyNozzleLocal(name, nozzleDocVals(old));
        renderInspectorNow(S.selUd); editFail('未生效：' + err); return;
      }
      if (canon(cand) === before) {          // dragged back to the current value: nothing to commit
        var same = nozzleFromDoc(card, name); if (same) applyNozzleLocal(name, nozzleDocVals(same));
        S.inspMsg = ''; renderInspectorNow(S.selUd); return;
      }
      S.overrides[file] = cand; S.docs[file] = cand;
      S.pendingSel = selKey; S.pendingKeepMsg = true;
      S.inspMsg = msg + '（未同步到卡片文本 / 未保存，点“保存到文件”写回）';
      renderCards();
      if (S.active === file) showCardEditor(cand, 'warn', esc(msg + '（尚未保存到 cards/）'));
      refreshScene({
        onError: function (errs) {           // server rejected the candidate -> roll back and show rule codes
          if (prevOv) S.overrides[file] = prevOv; else delete S.overrides[file];
          if (prevDoc) S.docs[file] = prevDoc; else delete S.docs[file];
          renderCards();
          if (S.active === file) {
            var showC = S.overrides[file] || S.docs[file] || S.base[file];
            if (showC) showCardEditor(showC, prevOv ? 'warn' : '', esc(prevOv ? '已回滚到上次未保存修改（未保存到 cards/）' : '已回滚为 cards/' + file));
          }
          var old = prevDoc ? nozzleFromDoc(prevDoc, name) : null;
          if (old) applyNozzleLocal(name, nozzleDocVals(old));
          S.sceneErr = []; S.pendingSel = null; S.pendingKeepMsg = false;
          S.inspMsg = '未生效（已回滚）：' + (errs || []).join('；');
          renderErrors(); setBadge(); updateExportBtn(); updateEditorButtons();
          if (S.selUd) renderInspectorNow(S.selUd);
        }
      });
    }).catch(function (e) { editFail('修改失败：' + e.message); });
  }
  function onSliderCommit(el, field) {
    var raw = el.value, v = Number(raw);
    if (raw === '' || !isFinite(v)) { S.inspMsg = '输入无效：请输入数字'; if (S.selUd) renderInspectorNow(S.selUd); return; }
    if (el.hasAttribute('data-slnum')) {
      var row = el.closest ? el.closest('.sl-row') : null;
      var rng = row ? row.querySelector('[data-slider]') : null;
      if (rng) {
        var mn = Number(rng.min), mx = Number(rng.max);
        rng.value = Math.min(mx, Math.max(mn, v));
      }
    }
    commitNozzleField(el.getAttribute('data-file'), el.getAttribute('data-nozzle'), field, v);
  }
  function dimsText(m) {
    var p = m.params;
    if (m.type === 'Box') return 'w ' + num(p.w * 1000, 0) + ' × h ' + num(p.h * 1000, 0) + ' × d ' + num(p.d * 1000, 0) + ' mm';
    if (m.type === 'Cylinder') return 'Ø' + num(p.rt * 2000, 0) + (Math.abs(p.rt - p.rb) > 1e-9 ? '/' + num(p.rb * 2000, 0) : '') + ' × h ' + num(p.h * 1000, 0) + ' mm';
    if (m.type === 'Torus') return 'R ' + num(p.R * 1000, 0) + ' / 管径 ' + num(p.tube * 2000, 0) + ' mm';
    if (m.type === 'Sphere') return 'Ø' + num(p.r * 2000, 0) + ' mm';
    return '';
  }

  /* ------------------------------------------------------------ panels */
  function setBadge() {
    var b = $('valid-badge');
    var errs = S.sceneErr || [];
    if (!S.selected.length) { b.className = 'badge warn'; b.textContent = '未选择参数卡'; }
    else if (errs.length) { b.className = 'badge bad'; b.textContent = '校验未通过 · ' + errs.length + ' 处问题'; }
    else if (S.scene) { b.className = 'badge ok'; b.textContent = '校验通过 · ' + S.selected.length + ' 张参数卡'; }
    else { b.className = 'badge warn'; b.textContent = '加载中…'; }
    var sb = $('site-badge');
    var eq0 = S.scene && S.scene.equipments[0];
    if (eq0) sb.textContent = 'SITE ' + eq0.pdms.site + '  /  ZONE ' + eq0.pdms.zone;
    else if (S.selected.length) {
      var c = S.cards.filter(function (x) { return x.file === S.selected[0]; })[0];
      if (c && c.site) sb.textContent = 'SITE ' + c.site + '  /  ZONE ' + c.zone;
    } else sb.textContent = 'SITE —  /  ZONE —';
  }

  function sceneNozzleWarnings() {
    var out = [];
    ((S.scene && S.scene.equipments) || []).forEach(function (eq) {
      (eq.nozzle_warnings || []).forEach(function (w) { out.push(w); });
    });
    return out;
  }
  function renderErrors() {
    var box = $('errors'), errs = S.sceneErr || [];
    if (!S.selected.length) { box.innerHTML = '<div class="err-line">请在左侧至少勾选一张参数卡。</div>'; return; }
    if (!errs.length && S.scene) {
      var ws = sceneNozzleWarnings();
      box.innerHTML = '<div class="ok-line">✓ 卡片校验通过，导出器预检通过（纯 ASCII / CRLF / 无重名 / 无 DESC 超长）</div>'
        + ws.map(function (w) {
          return '<div class="warn-line">[' + esc(w.severity || 'WARN') + '][' + esc(w.code) + '] ' + esc(w.message) + '</div>';
        }).join('');
      return;
    }
    box.innerHTML = errs.map(function (e) { return '<div class="err-line">' + esc(e) + '</div>'; }).join('');
  }

  function renderStats() {
    var box = $('stats');
    if (!S.scene) { box.innerHTML = ''; return; }
    var st = S.scene.stats, li = S.scene.listing || {};
    var items = [
      ['模型数', st.equipments, '个'],
      ['PDMS 粗模图元', st.coarse_prims, '个'],
      ['预览精细图元', st.detail_meshes, '个'],
      ['管口 NOZZLE', st.nozzles, '含起管 ' + st.tiein_nozzles],
      ['定位点 DATUM', st.datums, '个'],
      ['导出元素', li.elements || '—', (li.lines || '—') + ' 行']
    ];
    box.innerHTML = items.map(function (it) {
      return '<div class="stat"><span>' + esc(it[0]) + '</span><b>' + esc(it[1]) + ' <small>' + esc(it[2]) + '</small></b></div>';
    }).join('');
  }

  function renderLegend() {
    var box = $('legend');
    if (!S.scene) { box.innerHTML = ''; return; }
    var h = '';
    S.scene.equipments.forEach(function (eq) {
      var kind = eq.pdms.kind || 'EQUIPMENT';
      var isSt = kind === 'STRUCTURE';
      var ovrs = (eq.parts || []).filter(function (p) { return p.kind && p.kind !== kind; });
      var bg = ovrs.length ? 'linear-gradient(135deg,#d9a35a 50%,#5b93c4 50%)' : (isSt ? '#5b93c4' : '#d9a35a');
      var kLabel = kind, kCls = isSt ? 'st' : 'eq';
      if (ovrs.length) { kLabel = kind + ' + ' + (isSt ? 'EQUIPMENT' : 'STRUCTURE') + ' ×' + ovrs.length; kCls = 'mix'; }
      h += '<div class="lg-row" title="' + (ovrs.length ? '单件覆盖：' + esc(ovrs.map(function (p) { return p.id + '=' + p.kind; }).join('、')) : '') + '"><i style="background:' + bg + '"></i>' + esc(eq.equipment.name) + '（' + esc(eq.pdms.equipment) + '）'
        + '<span class="lg-kind ' + kCls + '">' + esc(kLabel) + '</span></div>';
    });
    S.scene.piping_equipments.forEach(function (p) {
      h += '<div class="lg-row"><i style="background:#2a6bcc"></i>示意管路 ' + esc(p.equipment) + '</div>';
    });
    h += '<span class="sep"></span>';
    h += '<div class="lg-row"><i style="background:#00a2e8;border-radius:50%"></i>设备管口 NOZZLE</div>';
    h += '<div class="lg-row"><i style="background:#ff8a1f;border-radius:50%"></i>起管管口（示意管路端）</div>';
    h += '<div class="lg-row"><i style="background:#7a3fd0;border-radius:50%"></i>定位点 DATUM</div>';
    h += '<div class="lg-row"><i style="background:transparent;border:1.5px dashed #ff6a1a"></i>PDMS 粗模轮廓</div>';
    box.innerHTML = h;
  }

  function renderDetails() {
    var box = $('details');
    if (!S.scene) { box.innerHTML = '<div class="muted">—</div>'; return; }
    var h = '';
    S.scene.equipments.forEach(function (eq) {
      h += '<details open><summary>' + esc(eq.equipment.name) + ' <small>' + esc(eq.pdms.equipment) + ' · ' + esc(eq.equipment.model) + '</small></summary><div class="body">';
      h += '<table class="mini"><tr><th>部件</th><th>LOD</th><th>粗模组</th><th style="text-align:right">图元</th></tr>';
      eq.parts.forEach(function (p) {
        h += '<tr><td title="' + esc(p.desc) + '">' + esc(p.id) + '</td>'
          + '<td><span class="lod ' + p.lod + '">' + p.lod + '</span></td>'
          + '<td>' + esc(p.coarse_group || '—') + '</td>'
          + '<td class="num">' + p.mesh_count + '</td></tr>';
      });
      h += '</table>';
      h += '<table class="mini"><tr><th>管口</th><th>朝向</th><th style="text-align:right">RADI×HEIG</th><th>说明</th></tr>';
      eq.nozzles.forEach(function (n) {
        h += '<tr><td><b>' + esc(n.name) + '</b></td><td>' + esc(n.dir) + '</td>'
          + '<td class="num">' + num(n.radi, 0) + '×' + num(n.heig, 0) + '</td>'
          + '<td title="' + esc((n.use ? n.use + ' · ' : '') + (n.basis || '')) + '">' + esc(n.desc) + '</td></tr>';
      });
      h += '</table></div></details>';
    });
    var groups = S.scene.piping_equipments;
    if (groups.length) {
      h += '<details><summary>外部示意管路 <small>' + groups.length + ' 个独立 EQUIPMENT（含起管管口）</small></summary><div class="body">';
      h += '<table class="mini"><tr><th>设备</th><th>起管管口</th><th>位置 PDMS (mm)</th></tr>';
      groups.forEach(function (g) {
        var n = g.nozzle;
        h += '<tr><td>' + esc(g.equipment) + '</td><td>' + esc(n.name) + ' <small>' + esc(n.dir) + '</small></td>'
          + '<td class="num">' + num(n.abs_mm[0], 0) + ' / ' + num(n.abs_mm[1], 0) + ' / ' + num(n.abs_mm[2], 0) + '</td></tr>';
      });
      h += '</table></div></details>';
    }
    box.innerHTML = h;
  }

  function renderCards() {
    var box = $('card-list');
    if (!S.cards.length) { box.innerHTML = '<div class="muted">cards/ 目录下没有参数卡</div>'; updateEditorButtons(); return; }
    box.innerHTML = S.cards.map(function (c) {
      var sel = S.selected.indexOf(c.file) >= 0, act = S.active === c.file;
      return '<div class="card-row' + (act ? ' active' : '') + '" data-file="' + esc(c.file) + '">'
        + '<input type="checkbox" data-act="chk"' + (sel ? ' checked' : '') + ' title="参与预览/导出">'
        + '<div class="card-name" data-act="open" title="点击载入编辑器（未保存的修改会保留）">' + esc(c.name || c.id)
        + '<small>' + esc(c.model || c.id) + ' · ' + esc(c.eq || '') + ' · ' + c.n_nozzles + ' 管口</small></div>'
        + '<span class="card-flags">'
        + (S.overrides[c.file] ? '<span class="card-flag mod" title="有未保存修改（已应用到预览和导出）">已改</span>' : '')
        + '<span class="card-flag ' + (c.valid ? 'ok' : 'bad') + '" title="' + esc((c.errors || []).join('\n')) + '">' + (c.valid ? '可用' : '有误') + '</span>'
        + '</span></div>';
    }).join('');
    updateEditorButtons();
    setBadge();
  }

  /* true when at least one selected card part will be exported as EQUIPMENT geometry
     (coarse/fine mode only affects EQUIPMENT; a structure-only selection exports the same) */
  function hasEquipmentForExport() {
    if (!S.scene) return false;
    var any = false;
    (S.scene.equipments || []).forEach(function (eq) {
      var ck = (eq.pdms && eq.pdms.kind) || eq.kind || 'EQUIPMENT';
      (eq.parts || []).forEach(function (p) {
        if ((p.kind || ck) === 'EQUIPMENT' && p.lod !== 'skip') any = true;
      });
    });
    return any;
  }

  function updateExportBtn() {
    var baseOk = !!S.scene && !(S.sceneErr || []).length && S.selected.length > 0 && !S.exporting && !S.snapshotting;
    var ok = baseOk && $('confirm-chk').checked;
    ['btn-export-coarse', 'btn-export-fine'].forEach(function (id) {
      var b = $(id); if (b) b.disabled = !ok;
    });
    // precheck / snapshot do not write the export files and need no confirm checkbox
    var pb = $('btn-precheck');
    if (pb) pb.disabled = !baseOk;
    var sb = $('btn-snapshot');
    if (sb) sb.disabled = !baseOk;
    var note = $('export-mode-note');
    if (note) {
      var structOnly = !!S.scene && S.selected.length > 0 && !(S.sceneErr || []).length && !hasEquipmentForExport();
      note.textContent = structOnly
        ? '当前仅含结构件（SCTN / PANEL），导出粗模与导出精模结果相同。'
        : '粗模：每部件一个包络体（粗模组按定义）；精模：逐图元导出。均不改卡片配置；文件名未手改时按模式自动命名为 PDMS_Models_coarse.txt / PDMS_Models_fine.txt。';
      note.className = 'ed-hint' + (structOnly ? ' warn' : '');
    }
  }

  /* ------------------------------------------------------------ data flow */
  function refreshScene(opts) {
    var seq = ++S.seq;
    // keep the current selection (and its edit note) across the rebuild
    var key = S.pendingSel || selKeyOf(S.selUd);
    var keepMsg = S.pendingKeepMsg;
    var wasType = S.typeApplying;
    S.pendingSel = null; S.pendingKeepMsg = false; S.typeApplying = false;
    if (!S.selected.length) {
      S.scene = null; S.sceneErr = []; clearStage();
      S.selUd = null; S.inspMsg = '';
      S.kindPick = null; S.kindWhole = false; S.typeMsg = ''; S.selId = '';
      renderInspector(null);
      renderErrors(); renderStats(); renderDetails(); renderLegend(); setBadge(); updateExportBtn(); updateEditorButtons();
      return;
    }
    apiPost('/api/scene', { files: S.selected, overrides: S.overrides }).then(function (res) {
      if (seq !== S.seq) return;          // a newer edit superseded this request
      if (!res.ok) {
        S.sceneErr = res.errors || ['场景生成失败'];
        if (wasType && S.typeMsg) S.typeMsg = '未生效：' + S.sceneErr.join('；');
        if (S.selUd) {
          S.inspMsg = '未生效：' + S.sceneErr.join('；');
          renderInspectorNow(S.selUd);
        }
        renderTypeBar(); renderErrors(); setBadge(); updateExportBtn();
        if (opts && typeof opts.onError === 'function') opts.onError(res.errors || ['场景生成失败']);
        return;
      }
      S.scene = res.scene; S.sceneErr = [];
      $('confirm-chk').checked = false;
      buildThree(S.scene);
      renderErrors(); renderStats(); renderDetails(); renderLegend(); setBadge(); updateExportBtn();
      if (!(key && selectByKey(key, keepMsg))) selectObject(null);
      if (opts && typeof opts.onOk === 'function') opts.onOk();
    }).catch(function (e) {
      if (seq !== S.seq) return;
      S.sceneErr = ['通信失败：' + e];
      if (wasType && S.typeMsg) S.typeMsg = '未生效：' + S.sceneErr.join('；');
      renderTypeBar(); renderErrors(); setBadge(); updateExportBtn();
      if (opts && typeof opts.onError === 'function') opts.onError(S.sceneErr);
    });
  }
  function loadState() {
    return apiGet('/api/state').then(function (st) {
      S.cards = st.cards || [];
      if (st.default_out) { $('out-name').value = st.default_out; S.outDirty = false; }
      return st;
    });
  }

  function edMsg(kind, html) {
    var el = $('editor-msg'); el.className = 'msg' + (kind ? ' ' + kind : ''); el.innerHTML = html || '';
  }
  /* paint the left JSON editor from an applied card object (text + buttons + msg) */
  function showCardEditor(card, kind, msg) {
    var ta = $('card-editor'), st = ta.scrollTop;
    ta.value = JSON.stringify(card, null, 2);
    ta.scrollTop = st;
    var file = S.active;
    $('editor-title').textContent = file + (S.overrides[file] ? ' · 已改未保存' : '');
    updateEditorButtons();
    edMsg(kind || '', msg || '');
  }
  function openCard(file) {
    if (!file) return;
    S.active = file;
    renderCards();
    if (S.overrides[file]) {          // keep unsaved edits when switching back to a card
      showCardEditor(S.overrides[file], 'warn', '此卡有未保存修改（已应用到预览和导出）。点“保存到文件”写回 cards/，或点“还原”放弃。');
      return;
    }
    apiGet('/api/card?file=' + encodeURIComponent(file)).then(function (res) {
      if (!res.ok) { if (S.active === file) edMsg('bad', (res.errors || ['无法读取卡片']).map(esc).join('<br>')); return; }
      if (S.active !== file) return;
      S.docs[file] = res.card;
      S.base[file] = cleanClone(res.card);
      showCardEditor(res.card, res.errors.length ? 'bad' : '', res.errors.length ? esc(res.errors.join('\n')) : '');
    });
  }
  function editorJson() {
    if (!S.active) { edMsg('bad', '请先点击左侧一张参数卡'); return null; }
    try {
      var obj = JSON.parse($('card-editor').value);
      if (!obj || typeof obj !== 'object' || Array.isArray(obj)) throw new Error('顶层必须是 JSON 对象');
      return obj;
    } catch (e) { edMsg('bad', 'JSON 解析失败：' + esc(e.message)); return null; }
  }

  function applyEditor() {
    if (S.sliderBusy) { edMsg('warn', '管口滑块拖动中：先松手提交（或取消拖动）再应用卡片文本'); return; }
    var obj = editorJson(); if (!obj) return;
    var file = S.active; if (!file) return;
    if (sameAsBase(file, obj)) {       // identical to cards/<file> on disk: keep it clean
      delete S.overrides[file];
      S.docs[file] = cleanClone(S.base[file] || obj);
      S.kindPick = null; S.kindWhole = false; S.typeMsg = '';
      renderCards(); renderTypeBar();
      showCardEditor(S.docs[file], '', '内容与 cards/' + esc(file) + ' 完全一致：不标记“已改”，也不改变左侧勾选状态。');
      if (S.selected.indexOf(file) >= 0) refreshScene();
      return;
    }
    var inSel = S.selected.indexOf(file) >= 0;
    S.overrides[file] = obj;
    S.docs[file] = obj;
    S.inspMsg = '';
    S.kindPick = null; S.kindWhole = false; S.typeMsg = '';
    renderCards(); renderTypeBar();
    if (inSel) {
      showCardEditor(obj, 'warn', '已应用到预览（尚未保存到 cards/）；点“保存到文件”写回。');
      refreshScene();
    } else {
      // never auto-check an unchecked card; the edit is kept (已改) and takes effect once ticked
      showCardEditor(obj, 'warn', '已记为“已改”；该卡未勾选，不参与预览 / 导出（不自动勾选，勾选后生效）。');
    }
  }
  function saveCard() {
    var obj = editorJson(); if (!obj) return;
    var oldFile = S.active;
    apiPost('/api/save_card', { file: oldFile, card: obj }).then(function (res) {
      if (!res.ok) { edMsg('bad', '保存失败：' + (res.errors || []).map(esc).join('<br>')); return; }
      delete S.overrides[oldFile]; delete S.docs[oldFile];
      if (oldFile !== res.file) delete S.base[oldFile];
      S.cards = res.cards || S.cards;
      var i = S.selected.indexOf(oldFile);
      if (i >= 0) S.selected[i] = res.file;
      S.docs[res.file] = obj;
      S.base[res.file] = cleanClone(obj);
      S.active = res.file;
      S.inspMsg = '';
      S.kindPick = null; S.kindWhole = false; S.typeMsg = '';
      renderCards(); renderTypeBar();
      showCardEditor(obj, 'ok', '已保存 cards/' + esc(res.file));
      refreshScene();
    });
  }
  function revertCard() {
    var file = S.active; if (!file) return;
    var had = !!S.overrides[file];
    delete S.overrides[file]; delete S.docs[file];
    S.inspMsg = '';
    S.kindPick = null; S.kindWhole = false; S.typeMsg = '';
    renderCards(); renderTypeBar();
    apiGet('/api/card?file=' + encodeURIComponent(file)).then(function (res) {
      if (!res.ok) { if (S.active === file) edMsg('bad', (res.errors || ['无法读取卡片']).map(esc).join('<br>')); return; }
      if (S.active !== file) return;
      S.docs[file] = res.card;
      S.base[file] = cleanClone(res.card);
      if (res.errors.length) { showCardEditor(res.card, 'bad', esc(res.errors.join('\n'))); return; }
      showCardEditor(res.card, '', '已还原为 cards/' + esc(file) + '（未保存的修改 / 未应用的输入已丢弃）');
    });
    if (had && S.selected.indexOf(file) >= 0) refreshScene();
  }
  function uploadCard(file) {
    var fr = new FileReader();
    fr.onload = function () {
      apiPost('/api/upload', { name: file.name, content: String(fr.result) }).then(function (res) {
        if (!res.ok) { edMsg('bad', '载入失败：' + (res.errors || []).map(esc).join('<br>')); return; }
        S.cards = res.cards || S.cards;
        if (S.selected.indexOf(res.file) < 0) S.selected.push(res.file);
        renderCards(); openCard(res.file); refreshScene();
      });
    };
    fr.readAsText(file, 'utf-8');
  }
  function doExport(mode) {
    if (S.exporting) return;
    mode = mode === 'coarse' ? 'coarse' : 'fine';
    var modeLabel = mode === 'coarse' ? '粗模' : '精模';
    var name = $('out-name').value.trim();
    if (!name || !S.outDirty) {        // untouched name -> per-mode default (never overwrite the other mode's file)
      name = 'PDMS_Models_' + mode + '.txt';
      $('out-name').value = name;
    }
    S.exporting = true; updateExportBtn();
    var box = $('export-result'); box.className = 'msg'; box.textContent = '导出' + modeLabel + '中…';
    apiPost('/api/export', {
      files: S.selected, overrides: S.overrides, filename: name, mode: mode, confirmed: true,
      snapshots: (S.snapshots && S.snapshots.tag === snapshotTag()) ? S.snapshots.files : []
    }).then(function (res) {
      S.exporting = false;
      if (!res.ok) {
        box.className = 'msg bad';
        box.innerHTML = (res.errors || ['导出失败']).map(esc).join('<br>');
      } else {
        box.className = 'msg';
        var bt = Object.keys(res.by_type).map(function (k) { return k + ' ' + res.by_type[k]; }).join(' · ');
        var ml = res.mode === 'coarse' ? '粗模' : res.mode === 'fine' ? '精模' : '卡片配置';
        var rb = (res.readback && res.readback.ok) ? ' · 回读自检通过' : '';
        box.innerHTML = '<div class="card-res"><b>已导出 ' + ml + ' · ' + esc(res.file) + '</b><br>'
          + res.lines + ' 行 · ' + res.bytes + ' 字节 · ' + res.elements + ' 元素' + rb + '<br>'
          + '<span style="font-size:11.5px">' + esc(bt) + '</span><br>'
          + desktopActions(res.file, res.download, res.report, res.report_download)
          + '<span class="cmd">PDMS: ' + esc(res.import_cmd) + '</span></div>';
      }
      updateExportBtn();
    }).catch(function (e) {
      S.exporting = false; box.className = 'msg bad'; box.textContent = '通信失败：' + e; updateExportBtn();
    });
  }

  /* dry-run preflight: coarse + fine built in memory, nothing written; summary shown in a modal */
  function renderPrecheck(results) {
    var html = '';
    results.forEach(function (x) {
      var r = x.res || {}, mode = x.mode;
      var label = mode === 'coarse' ? '粗模' : '精模';
      var ok = !!r.ok;
      html += '<section class="pk-sec"><h4>' + label + ' · ' + esc(r.file || ('PDMS_Models_' + mode + '.txt'))
        + ' <span class="pk-tag ' + (ok ? 'ok' : 'bad') + '">' + (ok ? '可导出' : '不通过') + '</span></h4>';
      if (ok) {
        var rb = (r.readback && r.readback.ok) ? '通过' : '未通过';
        html += '<div class="pk-line">' + r.lines + ' 行 · ' + r.bytes + ' 字节 · ' + r.elements
          + ' 元素 · 回读自检 ' + rb + '</div>';
        var bt = r.by_type || {}, ks = Object.keys(bt);
        html += '<div class="pk-chips">' + ks.map(function (k) {
          return '<span class="pk-chip">' + esc(k) + ' <b>' + bt[k] + '</b></span>';
        }).join('') + '</div>';
      } else {
        html += '<div class="pk-err">' + (r.errors || ['预检失败']).map(function (e) { return '<div>' + esc(e) + '</div>'; }).join('') + '</div>';
      }
      var v = r.validation;
      if (v && v.items && v.items.length) {
        html += '<div class="pk-sub">校验提示：ERROR ' + v.errors + ' · WARN ' + v.warnings + '</div><ul class="pk-list">';
        v.items.slice(0, 30).forEach(function (f) {
          html += '<li class="' + (f.severity === 'ERROR' ? 'bad' : 'warn') + '"><code>[' + esc(f.severity) + '][' + esc(f.code) + ']</code> ' + esc(f.message) + '</li>';
        });
        html += '</ul>';
      } else if (v) {
        html += '<div class="pk-sub">校验提示：无</div>';
      }
      html += '</section>';
    });
    $('precheck-body').innerHTML = html;
    $('precheck-modal').hidden = false;
  }

  function precheckExport() {
    if (S.exporting || !S.selected.length) return;
    S.exporting = true; updateExportBtn();
    var box = $('export-result'); box.className = 'msg'; box.textContent = '正在预检（粗模 / 精模，不写文件）…';
    var jobs = ['coarse', 'fine'].map(function (mode) {
      return apiPost('/api/export', {
        files: S.selected, overrides: S.overrides,
        filename: 'PDMS_Models_' + mode + '.txt', mode: mode, dry_run: true
      }).then(function (res) { return { mode: mode, res: res || { ok: false, errors: ['无响应'] } }; });
    });
    Promise.all(jobs).then(function (results) {
      S.exporting = false;
      var allOk = results.every(function (x) { return x.res && x.res.ok; });
      renderPrecheck(results);
      box.className = 'msg ' + (allOk ? 'ok' : 'bad');
      box.textContent = allOk ? '预检通过：粗模与精模均可导出（未写文件）。确认后可点“导出粗模 / 导出精模”。'
                              : '预检未通过，详见弹窗。';
      updateExportBtn();
    }).catch(function (e) {
      S.exporting = false; box.className = 'msg bad'; box.textContent = '预检通信失败：' + e; updateExportBtn();
    });
  }
  function closePrecheck() { var m = $('precheck-modal'); if (m) m.hidden = true; }

  /* ------------------------------------------- multi-view acceptance screenshots (验收图)
     iso / front / side / top, nozzle name labels hidden; canvas only (no UI panels).
     Files go to data/out/snapshots/<card-tag>/<view>.png via POST /api/snapshot; the latest
     set is attached to the next export so the engineering report lists it. Failure only
     shows an error and never blocks exporting. */
  function snapshotTag() {
    var ids = S.selected.map(function (f) { return String(f).replace(/\.json$/i, ''); }).sort();
    var tag = ids.join('+') || 'scene';
    if (tag.length > 80) {            // many cards: stable short tag instead of a huge folder name
      var h = 0;
      for (var i = 0; i < tag.length; i++) h = (h * 31 + tag.charCodeAt(i)) | 0;
      tag = 'SEL_' + ids.length + '_' + Math.abs(h).toString(36);
    }
    return tag;
  }

  function doSnapshot() {
    if (S.snapshotting || S.exporting || !S.scene || !S.selected.length) return;
    S.snapshotting = true; updateExportBtn();
    var box = $('export-result');
    box.className = 'msg'; box.textContent = '正在生成验收图（斜视 / 正视 / 侧视 / 俯视，隐藏名称标注）…';
    var tag = snapshotTag();
    var savedPos = camera.position.clone(), savedTgt = controls.target.clone();
    var savedLabels = labelG.visible, wasRotate = controls.autoRotate;
    controls.autoRotate = false;
    labelG.visible = false;
    var views = [['iso', '斜视'], ['front', '正视'], ['side', '侧视'], ['top', '俯视']];
    var files = [], errs = [];
    function restoreView() {
      labelG.visible = savedLabels;
      camera.position.copy(savedPos);
      controls.target.copy(savedTgt);
      controls.update();
      controls.autoRotate = wasRotate;
      renderer.render(scene, camera);
    }
    function linksHtml() {
      return files.map(function (f) {
        return '<a href="' + esc(f.download) + '">' + esc(f.label) + ' ' + esc(f.name) + '</a>';
      }).join(' · ');
    }
    var chain = Promise.resolve();
    views.forEach(function (v) {
      chain = chain.then(function () {
        if (!S.scene) throw new Error('场景已变化，已中止');
        frameAll(v[0]);
        renderer.render(scene, camera);
        var url = renderer.domElement.toDataURL('image/png');
        return apiPost('/api/snapshot', { card: tag, name: v[0] + '.png', png_base64: url }).then(function (res) {
          if (!res || !res.ok) throw new Error(((res && res.errors) || ['上传失败']).join('；'));
          files.push({ name: v[0] + '.png', label: v[1], download: res.download, rel: res.rel, path: res.path, bytes: res.bytes });
        }).catch(function (e) { errs.push(v[1] + ' ' + v[0] + '.png：' + e.message); });
      });
    });
    chain.then(function () {
      restoreView();
      S.snapshotting = false;
      if (files.length) S.snapshots = { tag: tag, files: files.map(function (f) { return f.rel; }) };
      updateExportBtn();
      var links = linksHtml();
      if (!errs.length) {
        box.className = 'msg ok';
        box.innerHTML = '<div class="card-res"><b>验收图已保存 ' + files.length + ' 张</b>（斜视 / 正视 / 侧视 / 俯视，已隐藏名称标注）<br>'
          + '<span style="font-size:11.5px">' + esc((files[0].path || '').replace(/[\\/][^\\/]+$/, '')) + '</span><br>'
          + links + ' · <button type="button" class="link-btn" data-act="open-out">打开导出目录</button></div>';
      } else {
        box.className = 'msg bad';
        box.innerHTML = '<div class="card-res"><b>验收图未全部保存（成功 ' + files.length + ' / ' + views.length + '）</b><br>'
          + (links ? links + ' · ' : '')
          + '<button type="button" class="link-btn" data-act="open-out">打开导出目录</button><br>'
          + '<span style="font-size:11.5px">' + errs.map(esc).join('<br>') + '</span></div>';
      }
    }).catch(function (e) {
      restoreView();
      S.snapshotting = false;
      updateExportBtn();
      box.className = 'msg bad';
      box.innerHTML = '<div class="card-res">生成验收图失败：' + esc(e && e.message || e) + '</div>';
    });
  }

  /* ------------------------------------------------------------ events */
  $('export-result').addEventListener('click', function (ev) {
    var b = ev.target.closest ? ev.target.closest('[data-act]') : null;
    if (!b) return;
    var act = b.getAttribute('data-act');
    var card = b.closest('.card-res');
    function tip(text) {
      if (!card) return;
      var t = card.querySelector('.saved-tip');
      if (!t) { t = document.createElement('div'); t.className = 'cmd saved-tip'; card.appendChild(t); }
      t.textContent = text;
    }
    if (act === 'open-out') {
      apiPost('/api/open_out', {}).then(function (r) {
        if (!r || !r.ok) tip('打开导出目录失败：' + ((r && r.errors) || ['未知错误']).join('；'));
      }).catch(function (e) { tip('打开导出目录失败：' + e); });
    }
  });

  /* topbar: locate the AI kit zip (data\AI_Kit\ParamCard_AI_Kit.zip) in Explorer */
  (function () {
    var b = $('btn-open-aikit'), msg = $('aikit-msg');
    if (!b) return;
    b.addEventListener('click', function () {
      b.disabled = true;
      if (msg) { msg.className = 'top-msg'; msg.textContent = '定位中…'; msg.title = ''; }
      apiPost('/api/open_ai_kit', {}).then(function (r) {
        b.disabled = false;
        if (r && r.ok) {
          if (msg) { msg.className = 'top-msg ok'; msg.textContent = '已定位：' + r.path; msg.title = r.path; }
        } else {
          if (msg) { msg.className = 'top-msg bad'; msg.textContent = '定位失败：' + ((r && r.errors) || ['未知错误']).join('；'); msg.title = (r && r.path) || ''; }
        }
      }).catch(function (e) {
        b.disabled = false;
        if (msg) { msg.className = 'top-msg bad'; msg.textContent = '定位失败：' + e; }
      });
    });
  })();
  $('card-list').addEventListener('click', function (ev) {
    var row = ev.target.closest ? ev.target.closest('.card-row') : null;
    if (!row) return;
    var file = row.getAttribute('data-file');
    if (ev.target && ev.target.getAttribute && ev.target.getAttribute('data-act') === 'chk') {
      var i = S.selected.indexOf(file);
      if (ev.target.checked) { if (i < 0) S.selected.push(file); }
      else if (i >= 0) S.selected.splice(i, 1);
      renderCards(); refreshScene();
    } else {
      openCard(file);
    }
  });
  $('file-input').addEventListener('change', function (ev) {
    var f = ev.target.files && ev.target.files[0];
    if (f) uploadCard(f);
    ev.target.value = '';
  });
  $('btn-apply').addEventListener('click', applyEditor);
  $('btn-save').addEventListener('click', saveCard);
  $('btn-revert').addEventListener('click', revertCard);
  $('type-bar').addEventListener('click', function (ev) {
    var b = ev.target.closest ? ev.target.closest('.seg-btn') : null;
    if (b) { if (!b.disabled) onTypePick(b.getAttribute('data-kind')); return; }
    if (ev.target.closest && ev.target.closest('#btn-kind-ok')) onKindConfirm();
  });
  $('kind-whole').addEventListener('change', function () {
    S.kindWhole = this.checked;
    renderTypeBar();
  });
  $('inspector').addEventListener('input', function (ev) {
    var el = ev.target;
    if (!el || !el.getAttribute) return;
    if (!el.getAttribute('data-slider')) return;   // range thumb only; number boxes commit on change
    var row = el.closest ? el.closest('.sl-row') : null;
    var twin = row ? row.querySelector('[data-slnum]') : null;
    if (twin) twin.value = el.value;
    S.sliderBusy = true;
    previewNozzleControls();
  });
  $('inspector').addEventListener('change', function (ev) {
    var el = ev.target;
    if (!el || !el.getAttribute) return;
    var path = el.getAttribute('data-edit');
    if (path) { onInspectorEdit(el.getAttribute('data-file'), path, el.value); return; }
    var sl = el.getAttribute('data-slider') || el.getAttribute('data-slnum');
    if (sl) { S.sliderBusy = false; onSliderCommit(el, sl); return; }
  });
  $('inspector').addEventListener('keydown', function (ev) {
    if (ev.key === 'Enter' && ev.target && ev.target.tagName === 'INPUT') { ev.preventDefault(); ev.target.blur(); }
  });
  $('confirm-chk').addEventListener('change', updateExportBtn);
  $('out-name').addEventListener('input', function () { S.outDirty = true; });
  $('btn-export-coarse').addEventListener('click', function () { doExport('coarse'); });
  $('btn-export-fine').addEventListener('click', function () { doExport('fine'); });
  $('btn-precheck').addEventListener('click', precheckExport);
  $('btn-snapshot').addEventListener('click', doSnapshot);
  $('precheck-close').addEventListener('click', closePrecheck);
  $('precheck-modal').addEventListener('click', function (ev) { if (ev.target === this) closePrecheck(); });
  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') closePrecheck(); });
  $('card-editor').addEventListener('input', function () {
    if (S.active) edMsg('warn', '已修改（未应用）— 点“应用并刷新预览”查看效果；点“保存到文件”写入 cards/。');
  });

  Array.prototype.forEach.call(document.querySelectorAll('#toolbar [data-view]'), function (b) {
    b.addEventListener('click', function () { frameAll(b.getAttribute('data-view')); });
  });
  $('btn-reset').addEventListener('click', function () { controls.autoRotate = false; $('btn-rotate').classList.remove('on'); frameAll('iso'); });
  $('btn-rotate').addEventListener('click', function () {
    controls.autoRotate = !controls.autoRotate;
    this.classList.toggle('on', controls.autoRotate);
  });

  window.addEventListener('resize', resize);
  if (window.ResizeObserver) new ResizeObserver(resize).observe(stage);

  function resize() {
    var w = stage.clientWidth, h = stage.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  resize();

  (function loop() {
    requestAnimationFrame(loop);
    controls.update();
    renderer.render(scene, camera);
    if (gizmo) gizmo.render();
  })();

  /* debug handle (harmless; handy for automated checks in the console) */
  window.__pc = {
    state: S, camera: camera, controls: controls, frameAll: frameAll,
    doSnapshot: doSnapshot, snapshotTag: snapshotTag,
    axes: { world: worldAxesG, selected: selTriadG, gizmo: gizmo },
    inferStructForPart: inferStructForPart,
    selectPart: function (eqName, partId) { return selectByKey({ kind: 'mesh', eq: eqName, part: partId }, false); },
    selectNozzle: function (eqName, name) { return selectByKey({ kind: 'nozzle', eq: eqName, name: name }, false); },
    selectDatum: function (name) { return selectByKey({ kind: 'datum', name: name }, false); }
  };

  /* ------------------------------------------------------------ boot */
  loadState().then(function () {
    S.selected = S.cards.filter(function (c) { return c.valid; }).map(function (c) { return c.file; });
    // optional deep link: ?only=WBFRAME[,ID2] -> preselect these cards only
    var only = (new URLSearchParams(location.search).get('only') || '').split(',').filter(Boolean);
    if (only.length) {
      var picked = S.selected.filter(function (f) {
        return only.indexOf(f) >= 0 || only.indexOf(f.replace(/\.json$/, '')) >= 0;
      });
      if (picked.length) S.selected = picked;
    }
    renderCards();
    var valid = S.cards.filter(function (c) { return c.valid; });
    var first = valid.filter(function (c) { return S.selected.indexOf(c.file) >= 0; })[0] || valid[0] || S.cards[0];
    if (first) openCard(first.file);
    refreshScene();
  });
})();
