import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { retainedStages, controlTransitionRoute, planOffice, workstationRoute, isEmployed, companyEntrance, arrivalRoute, departureRoute } from './office-layout.js';

// This scene is a view of the board's real members; it never creates demo workers.
const stage = document.getElementById('officeStage');
const hint = document.getElementById('officeHint');
const say = (message) => { if (hint) hint.textContent = message; };
if (stage) startOffice();

function startOffice() {
  const grid = { west: -6.5, east: 6.5, currentTop: -.8, bottom: 7, edge: 0 };
  let floorWidth = grid.east - grid.west;
  const rooms = Object.create(null), reservations = new Map();
  let layoutSignature = '', officePlan = null;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: false, alpha: true, powerPreference: 'low-power' });
  } catch (error) {
    stage.dataset.webglState = 'failed';
    stage.dataset.animationState = 'unavailable';
    say('当前设备无法启动 3D 场景，请使用成员列表查看真实进度。');
    return;
  }
  const style = document.createElement('style');
  style.textContent = `
    #officeStage{position:relative;overflow:hidden;isolation:isolate;touch-action:none;min-height:360px}
    #officeStage>canvas{display:block;width:100%;height:100%;outline:none;image-rendering:pixelated}
    .office-label-layer{position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:2}
    .office-person-label{position:absolute;display:inline-flex;align-items:center;justify-content:center;gap:5px;box-sizing:border-box;width:82px;min-width:82px;max-width:82px;height:25px;padding:4px 7px;border:2px solid #3b5566;border-radius:3px;background:#0d1822ee;color:#f0f8f4;font:600 11px/1.2 'Cascadia Mono',ui-monospace,Consolas,system-ui,sans-serif;white-space:nowrap;box-shadow:0 3px 0 #05090d,0 6px 12px #0006;transform:translate(-50%,-100%);transition:background .15s,border-color .15s;pointer-events:auto;cursor:pointer}
    .office-person-label strong{display:block;overflow:hidden;text-overflow:ellipsis;max-width:83px;font-weight:500}.office-person-label::before{content:"";width:6px;height:6px;border-radius:0;background:#aabed0;flex:none}.office-person-label[data-status="working"]::before{background:#4dffc4;box-shadow:0 0 6px #4dffc4}.office-person-label[data-status="completed"]::before{background:#e4c87c}.office-person-label[data-status="stopped"]::before{background:#8a9b9e}.office-person-label[data-status="error"]::before{background:#f09590}
    .office-person-label small{display:none}
    .office-task-tooltip{position:fixed;z-index:100;box-sizing:border-box;width:230px;max-width:calc(100vw - 16px);padding:10px 12px;border:2px solid #3f6a75;border-radius:4px;background:#0c1820f5;color:#d8e9e8;font:13px/1.55 system-ui,sans-serif;box-shadow:0 8px 24px #0004;pointer-events:none;transform:translateX(-50%);overflow:hidden}
    .office-task-tooltip[hidden]{display:none}.office-task-tooltip strong{display:block;font-size:13px;margin-bottom:4px;color:#abdfca}.office-task-tooltip p{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}
    .office-sleep-label{position:absolute;transform:translate(-50%,-100%);padding:3px 11px 4px;border:2px solid #8fc4ff;border-radius:999px;background:#12263ee6;color:#e4f2ff;font:800 20px/1.1 ui-monospace,'Cascadia Mono',Consolas,monospace;font-style:italic;letter-spacing:3px;text-shadow:0 0 8px #6fb6ff,0 0 16px #4a90ff;box-shadow:0 0 14px #4a90ff88,0 3px 0 #08111c;pointer-events:none;white-space:nowrap;animation:sleepBob 2.2s ease-in-out infinite}
     .office-sleep-label::after{content:"";position:absolute;left:50%;bottom:-9px;width:8px;height:8px;margin-left:-4px;border:2px solid #8fc4ff;border-radius:50%;background:#12263e}
     @keyframes sleepBob{0%,100%{margin-top:0;opacity:.82;filter:brightness(1)}50%{margin-top:-8px;opacity:1;filter:brightness(1.25)}}
     @media(prefers-reduced-motion:reduce){.office-sleep-label{animation:none}}
    .office-sleep-label[hidden]{display:none}
    .office-wait-label,.office-alert-label{position:absolute;box-sizing:border-box;transform:translate(-50%,-100%);pointer-events:none;border-radius:999px;background-color:#12263e;animation:sleepBob 2.2s ease-in-out infinite}
    .office-wait-label::after,.office-alert-label::after{content:"";position:absolute;left:50%;bottom:-9px;width:8px;height:8px;margin-left:-4px;border-radius:50%;background:#12263e}
    .office-wait-label{width:30px;height:30px;border:2px solid #ffd27a;box-shadow:0 0 14px #ffc85a88,0 3px 0 #08111c;background-image:linear-gradient(#ffdc8f,#ffdc8f),linear-gradient(#ffdc8f,#ffdc8f);background-repeat:no-repeat;background-size:2px 10px,8px 2px;background-position:12px 4px,12px 12px}
    .office-wait-label::after{border:2px solid #ffd27a}
    .office-alert-label{min-width:30px;height:30px;padding:0 9px;border:2px solid #ff8b7d;color:#ffe4df;text-align:center;font:900 20px/26px ui-monospace,'Cascadia Mono',Consolas,monospace;text-shadow:0 0 8px #ff6b5f,0 0 16px #ff4a3a;box-shadow:0 0 14px #ff5a4a99,0 3px 0 #08111c}
    .office-alert-label::after{border:2px solid #ff8b7d}
    .office-wait-label[hidden],.office-alert-label[hidden]{display:none}
    @media(prefers-reduced-motion:reduce){.office-wait-label,.office-alert-label{animation:none}}
    .office-person-label[data-busy="true"]{border-color:#4dffc4;box-shadow:0 0 12px #4dffc466,0 3px 0 #05090d;animation:busyGlow 2s ease-in-out infinite}
    .office-person-label[data-lifecycle="arriving"]{box-shadow:0 0 12px #83d9b866,0 3px 0 #05090d}.office-person-label[data-lifecycle="leaving"]{box-shadow:0 0 12px #d7b77f66,0 3px 0 #05090d}
    @keyframes busyGlow{0%,100%{box-shadow:0 0 6px #4dffc433,0 3px 0 #05090d}50%{box-shadow:0 0 16px #4dffc499,0 3px 0 #05090d}}
    @media(prefers-reduced-motion:reduce){.office-person-label[data-busy="true"]{animation:none}}
    .office-person-label.selected{border-color:#ffd666;background:#2f3a24f5;box-shadow:0 3px 0 #05090d,0 0 14px #ffd66655}
    .office-person-label[data-lifecycle="arriving"]{border-color:#83d9b8;background:#20443d}.office-person-label[data-lifecycle="leaving"]{border-color:#d7b77f;background:#403a2d}
    .office-person-label.hovered{border-color:#91d9d0;z-index:5}
    .office-person-label[data-status="error"] small{color:#ffaaa1}
    .office-person-label[data-status="working"] small{color:#8de0c6}
    .office-person-label[data-status="completed"] small{color:#e9d087}
    .office-empty{position:absolute;left:50%;bottom:14px;transform:translateX(-50%);max-width:90%;padding:8px 14px;border:1px solid #73949d33;border-radius:9px;background:#152830e6;color:#b9cfce;font:12px/1.6 system-ui;text-align:center;pointer-events:none;z-index:3}
  `;
  stage.append(style);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setClearColor(0x0a131a, 1);
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.08;
  renderer.domElement.setAttribute('aria-label', '像素公司三维场景，可拖动旋转、滚轮缩放、点击真实成员');
  renderer.domElement.setAttribute('role', 'img');
  renderer.domElement.tabIndex = 0;
  stage.append(renderer.domElement);
  stage.dataset.webglState = 'ready';
  stage.dataset.agentCount = '0';
  stage.dataset.animationState = 'running';
  stage.dataset.renderCount = '0';
  const labels = document.createElement('div');
  labels.className = 'office-label-layer';
  stage.append(labels);
  const sleepLabels = new Map(), waitLabels = new Map(), alertLabels = new Map();
  const taskTooltip = document.createElement('div'); taskTooltip.id = 'officeTaskTooltip'; taskTooltip.className = 'office-task-tooltip'; taskTooltip.setAttribute('role', 'tooltip'); taskTooltip.hidden = true;
  const tooltipName = document.createElement('strong'), tooltipTask = document.createElement('p'); taskTooltip.append(tooltipName, tooltipTask); document.body.append(taskTooltip);
  const empty = document.createElement('div');
  empty.className = 'office-empty';
  empty.textContent = '主控首格已就位 · 添加工作环节后逐格扩展';
  stage.append(empty);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0a131a);
  scene.fog = new THREE.Fog(0x0a131a, 70, 150);
  // Keep every dynamically added room visible at the overview scale.
  const camera = new THREE.OrthographicCamera(-17, 17, 13, -13, 0.1, 1000);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = .09;
  controls.enablePan = true;
  controls.minZoom = .55;
  controls.maxZoom = 16;
  controls.minPolarAngle = .18;
  controls.maxPolarAngle = Math.PI * .47;
  controls.target.set((grid.west + grid.east) / 2, .3, (grid.currentTop + grid.bottom) / 2);
  const home = () => {
    const distance = Math.max(1, Math.hypot(floorWidth, grid.bottom - grid.currentTop) / 50);
    camera.position.set((grid.west + grid.east) / 2 + 26.5 * distance, 33 * distance, (grid.currentTop + grid.bottom) / 2 + 34.4 * distance);
    camera.zoom = 1;
    document.querySelectorAll('#officeRooms button').forEach(button => button.setAttribute('aria-pressed', 'false'));
    controls.target.set((grid.west + grid.east) / 2, .3, (grid.currentTop + grid.bottom) / 2);
    camera.updateProjectionMatrix();
    controls.update();
    if (officePlan) resize();
    needsFrame = true;
  };
  let needsFrame = true;
  home();
  scene.add(new THREE.HemisphereLight(0x9fc4ff, 0x2a2438, 1.9));
  const sun = new THREE.DirectionalLight(0xffd9a8, 3.0);
  sun.position.set(-10, 22, 16);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -26, right: 26, top: 26, bottom: -26, near: 1, far: 90 });
  sun.shadow.camera.updateProjectionMatrix();
  sun.shadow.bias = -.0006;
  sun.shadow.normalBias = .04;
  scene.add(sun);
  const rim = new THREE.DirectionalLight(0xff7fc0, .7); rim.position.set(-14, 6, -16); scene.add(rim);
  const fill = new THREE.DirectionalLight(0x4fd6ff, 1.3);
  fill.position.set(16, 8, -12);
  scene.add(fill);

  const materials = new Map();
  const boxGeometry = new THREE.BoxGeometry(1, 1, 1);
  const cylinderGeometry = new THREE.CylinderGeometry(1, 1, 1, 8);
  const mat = (color, glow = false) => {
    const key = `${color}:${glow}`;
    if (!materials.has(key)) materials.set(key, new THREE.MeshStandardMaterial({ color, roughness: .84, metalness: 0, ...(glow ? { emissive: color, emissiveIntensity: .4 } : {}) }));
    return materials.get(key);
  };
  const box = (parent, x, y, z, w, h, d, color, shadow = true) => {
    const mesh = new THREE.Mesh(boxGeometry, mat(color));
    mesh.position.set(x, y, z); mesh.scale.set(w, h, d);
    mesh.castShadow = shadow; mesh.receiveShadow = true; parent.add(mesh); return mesh;
  };
  const glow = (parent, x, y, z, w, h, d, color) => { const m = box(parent, x, y, z, w, h, d, color, false); m.material = mat(color, true); return m; };
  const mix = (a, b, t) => new THREE.Color(a).lerp(new THREE.Color(b), t);
  function tiled(mesh, w, d, a, b) {
    const c = document.createElement('canvas'); c.width = c.height = 16; const x = c.getContext('2d');
    x.fillStyle = '#' + a.getHexString(); x.fillRect(0, 0, 16, 16); x.fillStyle = '#' + b.getHexString(); x.fillRect(0, 0, 8, 8); x.fillRect(8, 8, 8, 8);
    x.fillStyle = '#00000030'; x.fillRect(0, 0, 16, 1); x.fillRect(0, 0, 1, 16);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.magFilter = THREE.NearestFilter; t.minFilter = THREE.NearestFilter;
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(Math.max(1, Math.round(w / 1.2)), Math.max(1, Math.round(d / 1.2)));
    textTextures.push(t); const m = new THREE.MeshStandardMaterial({ map: t, roughness: .7 }); layoutMaterials.push(m); mesh.material = m; return mesh;
  }
  const cylinder = (parent, x, y, z, r, h, color) => {
    const mesh = new THREE.Mesh(cylinderGeometry, mat(color));
    mesh.position.set(x, y, z); mesh.scale.set(r, h, r); mesh.castShadow = true; mesh.receiveShadow = true; parent.add(mesh); return mesh;
  };
  const staticGroup = new THREE.Group(); scene.add(staticGroup);
  const textTextures = [];
  function sign(text, x, z, color) {
    const g = new THREE.Group(); g.position.set(x, .08, z); g.rotation.y = 0; staticGroup.add(g);
    // Compact wall plaque: no freestanding frame between the camera and the people.
    box(g, 0, 1.75, 0, 6.4, 1.1, .16, 0x0f1b24);
    glow(g, 0, 2.33, 0, 6.5, .08, .18, color);
    glow(g, 0, 1.17, 0, 6.5, .06, .18, color);
    for (const s of [-1, 1]) { box(g, s * 3.1, 1.0, .02, .12, 1.0, .1, 0x2a3a4a); }
    const canvas = document.createElement('canvas'); canvas.width = 1220; canvas.height = 180;
    const c = canvas.getContext('2d'); c.fillStyle = '#0b1620'; c.fillRect(0, 0, 1220, 180); c.fillStyle = '#ffffff0d'; for (let y = 0; y < 180; y += 6) c.fillRect(0, y, 1220, 2);
    c.fillStyle = '#' + new THREE.Color(color).getHexString(); c.fillRect(0, 0, 14, 180); c.fillRect(1206, 0, 14, 180);
    let fs = 124; const label = String(text); c.textAlign = 'center'; c.textBaseline = 'middle';
    do { c.font = `bold ${fs}px "Microsoft YaHei", "PingFang SC", system-ui, sans-serif`; fs -= 4; } while (c.measureText(label).width > 1100 && fs > 40);
    c.shadowColor = '#' + new THREE.Color(color).getHexString(); c.shadowBlur = 18; c.fillStyle = '#f2fffa'; c.fillText(label, 610, 94);
    const texture = new THREE.CanvasTexture(canvas); texture.colorSpace = THREE.SRGBColorSpace; texture.anisotropy = 4; texture.minFilter = THREE.LinearFilter; textTextures.push(texture);
    const faceMaterial = new THREE.MeshBasicMaterial({ map: texture }); layoutMaterials.push(faceMaterial);
    const face = new THREE.Mesh(boxGeometry, faceMaterial); face.position.set(0, 1.75, .102); face.scale.set(6.1, .9, .025); g.add(face);
    return g;
  }
  const layoutMaterials = [];
  function clearArchitecture() {
    staticGroup.clear();
    for (const texture of textTextures.splice(0)) texture.dispose();
    for (const material of layoutMaterials.splice(0)) material.dispose();
  }
  function plant(x, z) {
    box(staticGroup, x, .3, z, .6, .6, .6, 0xc2704a);
    box(staticGroup, x, .62, z, .66, .08, .66, 0x8f4e32);
    box(staticGroup, x, .85, z, .65, .8, .6, 0x2f9e63);
    box(staticGroup, x + .15, 1.2, z, .5, .55, .48, 0x58d58a);
    box(staticGroup, x - .2, 1.35, z, .3, .4, .3, 0x8cf0a8);
  }
  function roomDetails(room) {
    const side = Math.sign(room.x) || 1, bz = room.back;
    const rr = (n) => { let s = (room.index + 3) * 9301 + n * 49297; s = (s * 233280 + 1) % 233280; return s / 233280; };
    const sx = room.x - side * 4.3, sz = bz + .5;
    box(staticGroup, sx, .95, sz, 2.1, 1.9, .5, 0x4a3426);
    for (let sh = 0; sh < 4; sh++) {
      box(staticGroup, sx, .12 + sh * .52, sz - .02, 2.0, .06, .5, 0x6a4a34);
      let bx = sx - .9; let n = 0;
      while (bx < sx + .85) { const w = .1 + rr(sh * 20 + n) * .1, h = .28 + rr(sh * 20 + n + 7) * .14; box(staticGroup, bx + w / 2, .15 + sh * .52 + h / 2, sz - .02, w, h, .3, [0xe05a5a, 0x4fb8ff, 0xffd166, 0x7fe0a8, 0xb48cff, 0xf2f2f2][Math.floor(rr(sh * 20 + n + 3) * 6)], false); bx += w + .02; n++; }
    }
    const cx = room.x + side * 3.5;
    box(staticGroup, cx, .45, bz + .6, .6, .9, .5, 0xdfe8ef); glow(staticGroup, cx, 1.2, bz + .6, .42, .55, .4, 0x7fd8ff); box(staticGroup, cx, .62, bz + .34, .12, .1, .08, 0x2b3544, false);
    const wx = room.x - side * 1.6;
    box(staticGroup, wx, .55, bz + 1.1, 1.7, 1.1, .08, 0xf2f4f6);
    for (let i = 0; i < 4; i++) glow(staticGroup, wx - .4 + (i % 2) * .5, .9 - i * .15, bz + 1.15, .5 + (i % 3) * .15, .04, .02, [0xff7fa6, 0x4fb8ff, 0x3fe0b4, 0xffb347][i]);
    box(staticGroup, wx, .06, bz + 1.1, 1.8, .06, .5, 0x3a4048);
    box(staticGroup, room.x + side * 5.1, .62, bz + .11, .5, .5, .04, 0x10161e); glow(staticGroup, room.x + side * 5.1, .62, bz + .13, .08, .08, .02, 0xffffff);
    for (let row = 0; row < Math.ceil(room.seatCount / 3); row++) {
      const rz = bz + 3.2 + row * 3.6;
      box(staticGroup, room.x, .072, rz, room.w - 1.4, .012, 2.5, mix(room.color, 0x101820, .62).getHex(), false);
      glow(staticGroup, room.x, .08, rz - 1.27, room.w - 1.4, .008, .04, room.color);
      glow(staticGroup, room.x, .08, rz + 1.27, room.w - 1.4, .008, .04, room.color);
    }
  }
  function buildArchitecture(plan) {
    clearArchitecture();
    const centerZ = (grid.currentTop + grid.bottom) / 2, centerX = (grid.west + grid.east) / 2, depth = grid.bottom - grid.currentTop;
    // Build only occupied cells and the spine; an odd final cell leaves no fake hall opposite it.
    box(staticGroup, 0, -.5, centerZ, plan.hallway, .8, depth, 0x0c141b);
    tiled(box(staticGroup, 0, -.06, centerZ, plan.hallway, .12, depth, 0x2a3a46), plan.hallway, depth, new THREE.Color(0x1b2733), new THREE.Color(0x202e3b));
    for (const s of [-1, 1]) glow(staticGroup, s * (plan.hallway / 2 - .1), .02, centerZ, .08, .05, depth, 0x35e0ff);
    for (let z = .3; z < plan.bottom; z += 1.6) glow(staticGroup, 0, .05, z, .1, .025, .5, 0xffd27a);
    for (const room of plan.rooms) {
      const apron = room.back + room.d < plan.bottom - 1 ? 1.4 : .55;
      box(staticGroup, room.x, -.5, room.z + apron / 2, room.w, .8, room.d + apron, 0x0c141b);
      box(staticGroup, room.x, -.06, room.z + apron / 2, room.w, .12, room.d + apron, 0x1a2530);
      const tintA = mix(room.color, 0x141c26, .84), tintB = mix(room.color, 0x141c26, .78);
      tiled(box(staticGroup, room.x, .015, room.z, room.w, .1, room.d, 0x888888), room.w, room.d, tintA, tintB);
      // Cutaway outer walls leave the hallway and all row aisles open.
      box(staticGroup, room.x, .55, room.back, room.w, 1.1, .16, 0x1e2b3a);
      glow(staticGroup, room.x, .78, room.back + .09, room.w - 1.6, .26, .03, mix(room.color, 0xffffff, .25).getHex());
      box(staticGroup, room.x + Math.sign(room.x) * room.w / 2, .3, room.z, .16, .6, room.d, 0x1e2b3a);
      glow(staticGroup, room.x + Math.sign(room.x) * room.w / 2, .62, room.z, .18, .05, room.d, room.color);
      glow(staticGroup, room.x, .11, room.back + .14, room.w - .3, .05, .09, room.color);
      sign(room.title, room.x, room.back + .25, room.color);
      for (let row = 0; row < Math.ceil(room.slots.size / 3); row++) {
        box(staticGroup, room.x, .077, room.back + 4.5 + row * 3.6, room.w - .4, .015, .045, 0xa89b81, false);
      }
      plant(room.x + Math.sign(room.x) * 4.8, room.back + .85);
      roomDetails(room);
    }
    const entrance = companyEntrance(plan);
    glow(staticGroup, entrance.x, .11, entrance.z - .25, 1.9, .04, .5, 0x3fe0b4);
    for (const side of [-1, 1]) glow(staticGroup, side * .24, .14, entrance.z - .25, .1, .02, .32, 0xffffff);
  }

  // The first grid cell contains the control desk and a compact rest corner.
  const television = new THREE.Group(); television.position.set(3.2, 0, 0); scene.add(television);
  box(television, 0, .51, 0, 2.4, 1.02, .8, 0x2b3646);
  box(television, 0, 1.57, 0, 2.25, 1.38, .18, 0x10161e);
  glow(television, 0, 1.58, .105, 2.03, 1.14, .025, 0x1b6f80);
  const tvPixels = [];
  for (let i = 0; i < 10; i++) {
    const x = -.81 + (i % 5) * .4, y = 1.32 + Math.floor(i / 5) * .43;
    const pixel = box(television, x, y, .13, .26, .24, .018, i % 3 ? 0x5dffd0 : 0xffd27a, false); pixel.material = mat(i % 3 ? 0x5dffd0 : 0xffd27a, true);
    tvPixels.push({ pixel, x });
  }
  let lastTVBeat = -1;
  function updateTelevision() {
    if (reduced || paused || !active) return;
    const beat = Math.floor(elapsed * 2); if (beat === lastTVBeat) return; lastTVBeat = beat;
    tvPixels.forEach(({pixel, x}, index) => { pixel.position.x = x + ((beat + index) % 3 - 1) * .035; });
    stage.dataset.tvFrame = String(beat);
  }

  const actors = new Map(), departingActors = new Map();
  let membersInitialized = false;
  stage.dataset.recruitmentCount = '0'; stage.dataset.departureCount = '0';
  stage.dataset.dismissalCount = '0'; stage.dataset.hiredCount = '0';
  const actorGroup = new THREE.Group(); scene.add(actorGroup);
  const edgeGroup = new THREE.Group(); scene.add(edgeGroup);
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  const projected = new THREE.Vector3();
  let board = { members: [], edges: [] };
  let selectedId = null;
  let hoveredId = null;
  let paused = false;
  // The module can arrive after the tab switch event; the panel is authoritative.
  const officeIsVisible = () => !document.hidden && !document.getElementById('officePanel')?.hidden;
  let active = officeIsVisible();
  let contextLost = false;
  let raf = 0;
  let lastFrame = 0;
  let lastTime = performance.now();
  let elapsed = 0;
  let width = 1, height = 1;
  const media = window.matchMedia('(prefers-reduced-motion: reduce)');
  let reduced = media.matches;
  const statusNames = { working: '工作中', waiting: '等待中', completed: '已完成', stopped: '已停止', error: '需要关注' };
  const roleNames = { coordinator: '协调者', worker: '执行者', verifier: '复核者' };
  const colorByStatus = { working: 0x4dffc4, waiting: 0x9db8ff, completed: 0xffd666, stopped: 0x7b8794, error: 0xff6b5f };
  const hash = (value) => { let h = 2166136261; for (const c of String(value)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };
  const isDormant = (m) => !m.isRoot && ['completed', 'stopped'].includes(m.status);
  const rootIdle = (m) => !!m.isRoot && ['waiting', 'completed', 'stopped'].includes(m.status);
  const roomFor = (m) => m.isRoot ? '__control__' : String(m.stageId || '__unassigned__');

  function desk(color) {
    const g = new THREE.Group();
    box(g, 0, .75, 0, 1.5, .14, .83, 0xc99a68);
    box(g, 0, .83, -.02, 1.44, .02, .77, 0xe0b583, false);
    box(g, -.58, .37, 0, .09, .73, .6, 0x2b3544); box(g, .58, .37, 0, .09, .73, .6, 0x2b3544);
    box(g, 0, 1.16, .18, .92, .66, .09, 0x10161e);
    const screen = box(g, 0, 1.17, .121, .78, .49, .023, color, false); screen.material = mat(color, true);
    box(g, 0, .9, .19, .07, .25, .07, 0x2b3544);
    box(g, 0, .86, -.3, .63, .035, .21, 0x1c2430);
    for (let i = 0; i < 4; i++) for (let j = 0; j < 2; j++) box(g, -.24 + i * .16, .88, -.35 + j * .08, .12, .015, .06, 0x39465a, false);
    box(g, .5, .9, .1, .3, .03, .22, 0xfff3d0, false);
    box(g, -.4, .93, -.05, .05, .2, .05, 0x2b3544); glow(g, -.4, 1.06, -.05, .14, .05, .14, 0xfff0b0);
    glow(g, .53, .86, -.28, .1, .045, .14, 0xff7fa6);
    box(g, -.6, .9, .1, .16, .16, .16, 0xf2f2f2); box(g, -.6, .99, .1, .12, .02, .12, 0x6b4a32);
    for (let i = 0; i < 3; i++) box(g, -.27 + i * .12, 1.28 - i * .085, .102, .23 + i * .12, .023, .008, 0xdae9d1, false);
    box(g, 0, .43, -.86, .65, .13, .59, 0x3a4d7a);
    box(g, 0, .67, -1.13, .66, .48, .1, 0x4b62a0);
    cylinder(g, 0, .22, -.86, .08, .35, 0x1b2230);
    box(g, 0, .08, -.86, .7, .07, .08, 0x1b2230);
    return g;
  }
  function officeChair() {
    const g = new THREE.Group();
    box(g, 0, .43, 0, .82, .13, .72, 0x3a4d7a);
    box(g, 0, .78, .35, .84, .65, .14, 0x4b62a0);
    for (const side of [-1, 1]) {
      // Armless sides allow a seated person to step out into the row aisle.
      box(g, side * .3, .21, .23, .09, .43, .09, 0x435a59);
      box(g, side * .3, .21, -.23, .09, .43, .09, 0x435a59);
    }
    return g;
  }
  function executiveDesk() {
    const g = new THREE.Group(); g.userData.kind = 'executive-desk';
    box(g, 0, 1.02, 0, 3.1, .2, 1.25, 0x5a3b2a);
    glow(g, 0, 1.125, 0, 3.1, .02, 1.25, 0xe8b64c);
    box(g, 0, .53, .48, 2.9, .9, .16, 0x3a2a22);
    for (const side of [-1, 1]) box(g, side * 1.12, .51, 0, .58, .94, 1.08, 0x472f24);
    box(g, -.5, 1.42, .17, .9, .57, .12, 0x233e46); box(g, -.5, 1.18, .17, .12, .3, .12, 0x526d70);
    box(g, -.5, 1.14, -.33, .75, .035, .23, 0xb5b9a1);
    const phone = new THREE.Group(); phone.position.set(.8, 1.17, -.13); g.add(phone); phone.userData.kind = 'desk-phone';
    box(phone, 0, 0, 0, .55, .11, .34, 0x223d43); box(phone, 0, .1, 0, .6, .1, .13, 0x3d5b60);
    const tray = new THREE.Group(); tray.position.set(.75, 1.17, .32); g.add(tray); tray.userData.kind = 'document-tray';
    box(tray, 0, 0, 0, .55, .06, .36, 0xa8b8aa); box(tray, 0, .045, 0, .43, .025, .27, 0xe6dcc4);
    box(g, 0, .45, -.98, .92, .17, .85, 0x324b4a); box(g, 0, .98, -1.31, .94, 1.18, .18, 0x324b4a);
    cylinder(g, 0, .23, -.98, .12, .4, 0x3e5554); box(g, 0, .07, -.98, 1, .1, .1, 0x3e5554);
    return g;
  }
  const personalStations = new Map(), seatFurniture = new Map();
  let inventoryRooms = [], inventoryKey = null;
  function restoreInventory() {
    const key = board.runId ? 'swarm-hq-layout-v1:' + JSON.stringify([board.runId, board.since || '']) : '';
    if (inventoryKey === key) return;
    inventoryKey = key; inventoryRooms = []; reservations.clear(); layoutSignature = '';
    for (const station of seatFurniture.values()) station.furniture.removeFromParent();
    seatFurniture.clear(); personalStations.clear();
    if (!key) return;
    try {
      const saved = JSON.parse(localStorage.getItem(key) || 'null');
      if (saved?.version !== 1 || !Array.isArray(saved.rooms)) return;
      const employed = new Map(board.members.filter(isEmployed).map(member => [String(member.id), roomFor(member)]));
      const seen = new Set();
      for (const room of saved.rooms.slice(0, 200)) {
        if (typeof room.id !== 'string' || room.id === '__control__' || seen.has(room.id) || typeof room.title !== 'string' || !Number.isInteger(room.seatCount) || room.seatCount < 0 || room.seatCount > 3000) continue;
        seen.add(room.id);
        inventoryRooms.push({ id: room.id, title: room.title, declared: room.declared === true, seatCount: room.seatCount });
        const slots = new Map(), occupied = new Set();
        for (const pair of (Array.isArray(room.slots) ? room.slots : [])) {
          if (!Array.isArray(pair)) continue;
          const [id, slot] = pair;
          if (employed.get(id) !== room.id || !Number.isInteger(slot) || slot < 0 || slot >= room.seatCount || occupied.has(slot)) continue;
          slots.set(id, slot); occupied.add(slot);
        }
        reservations.set(room.id, slots);
      }
    } catch { /* Storage is optional; real members remain the source of all actors. */ }
  }
  function persistInventory() {
    if (!inventoryKey) return;
    try {
      localStorage.setItem(inventoryKey, JSON.stringify({ version: 1, rooms: inventoryRooms.map(room => ({ ...room, slots: [...(reservations.get(room.id) || [])] })) }));
    } catch { /* A full or disabled browser store must not break the scene. */ }
  }
  const rootRest = { furniture: officeChair(), target: new THREE.Vector3(3.2, .09, 0), scale: 1, kind: 'tv' };
  const rootDesk = { furniture: executiveDesk(), target: new THREE.Vector3(), scale: 1, kind: 'executive' };
  scene.add(rootDesk.furniture, rootRest.furniture);
  function reservePersonalMembers() {
    restoreInventory();
    const stages = retainedStages(board, inventoryRooms);
    // Explicit stage deletion is independent of leaving. Keep its floor only while
    // a real colleague is still walking out, then honor the deletion.
    for (const room of officePlan?.rooms || []) {
      if (room.isControl || stages.some(stage => stage.id === room.id)) continue;
      if ([...departingActors.values()].some(actor => actor.room === room.id)) {
        stages.splice(Math.min(room.index - 1, stages.length), 0, { id: room.id, title: room.title, members: [], declared: true, seatCount: room.seatCount, pendingRemoval: true });
      }
    }
    for (const [roomId, slots] of reservations) for (const id of slots.keys()) {
      const actor = actors.get(id);
      if (actor && !actor.member.isRoot && roomFor(actor.member) !== roomId && !departingActors.has(id)) slots.delete(id);
    }
    const departureHomes = new Map([...departingActors.values()].map(actor => [actor.id, actor.homeStation?.target.clone()]));
    const signature = JSON.stringify(stages.map(stage => [stage.id, stage.title, stage.members.map(m => String(m.id)).sort(), stage.seatCount, !!stage.declared, !!stage.pendingRemoval]));
    if (signature === layoutSignature) {
      for (const actor of actors.values()) if (!actor.member.isRoot) actor.homeStation = personalStations.get(actor.id);
      persistInventory(); return;
    }
    layoutSignature = signature;
    const previous = officePlan;
    officePlan = planOffice(stages, reservations);
    layoutSignature = JSON.stringify(officePlan.rooms.slice(1).map(room => [room.id, room.title, room.members.map(m => String(m.id)).sort(), room.seatCount, !!room.declared, !!room.pendingRemoval]));
    inventoryRooms = officePlan.rooms.filter(room => !room.isControl && !room.pendingRemoval).map(room => ({ id: room.id, title: room.title, declared: !!room.declared, seatCount: room.seatCount }));
    persistInventory();
    for (const key of Object.keys(rooms)) delete rooms[key];
    for (const room of officePlan.rooms) rooms[room.id] = room;
    grid.west = officePlan.west; grid.east = officePlan.east;
    grid.currentTop = officePlan.top; grid.bottom = officePlan.bottom;
    floorWidth = grid.east - grid.west;
    buildArchitecture(officePlan);
    const wantedSeats = new Set(), wantedMembers = new Set();
    for (const room of officePlan.rooms) {
      room.seats.forEach((position, slot) => {
        const key = JSON.stringify([room.id, slot]); wantedSeats.add(key);
        let station = seatFurniture.get(key);
        if (!station) {
          station = { furniture: desk(room.color), target: new THREE.Vector3(), scale: 1, kind: 'desk' };
          scene.add(station.furniture); seatFurniture.set(key, station);
        }
        station.roomId = room.id; station.target.set(position.x, .09, position.z);
        station.furniture.position.set(position.x, .09, position.z - .86); station.furniture.rotation.y = Math.PI;
      });
      for (const member of room.members) {
        const id = String(member.id), slot = room.slots.get(id); wantedMembers.add(id);
        const station = seatFurniture.get(JSON.stringify([room.id, slot]));
        personalStations.set(id, station);
        const actor = actors.get(id); if (actor) actor.homeStation = station;
      }
    }
    for (const [key, station] of seatFurniture) if (!wantedSeats.has(key)) { station.furniture.removeFromParent(); seatFurniture.delete(key); }
    for (const id of personalStations.keys()) if (!wantedMembers.has(id) && !departingActors.has(id)) personalStations.delete(id);
    stage.dataset.workstationCount = String(seatFurniture.size);
    const control = officePlan.rooms[0];
    rootDesk.target.set(control.work.x, .09, control.work.z);
    rootRest.target.set(control.rest.x, .09, control.rest.z);
    rootDesk.furniture.position.set(rootDesk.target.x, .09, rootDesk.target.z - .98);
    rootDesk.furniture.rotation.y = Math.PI;
    rootRest.furniture.position.copy(rootRest.target);
    television.position.set(rootRest.target.x, .09, rootRest.target.z - 2.1);
    // Architecture moves atomically so existing actors never walk through newly placed walls.
    for (const actor of actors.values()) {
      const station = actor.member.isRoot ? (rootIdle(actor.member) ? rootRest : rootDesk) : actor.homeStation;
      if (!station) continue;
      if (actor.lifecycle === 'arriving') {
        actor.group.position.set(0, .09, companyEntrance(officePlan).z);
        actor.target.copy(station.target);
        actor.route = arrivalRoute(officePlan, station.target).map(point => new THREE.Vector3(point.x, .09, point.z));
      } else {
        actor.group.position.copy(station.target); actor.target.copy(station.target); actor.route = [];
      }
      if (actor.delivery) {
        const queue = deliveryQueues.get(actor.id) || [];
        queue.unshift({ id: actor.delivery.id, targets: actor.delivery.targets.slice(actor.delivery.index), text: actor.delivery.text, expires: elapsed + 120 });
        deliveryQueues.set(actor.id, queue); actor.delivery = null; actor.document.visible = false;
      }
    }
    for (const actor of departingActors.values()) {
      const position = rooms[actor.room]?.stations.get(actor.id), station = actor.homeStation;
      if (position && station) {
        station.target.set(position.x, .09, position.z);
        station.furniture.position.set(position.x, .09, position.z - .86);
        if (departureHomes.get(actor.id)?.distanceTo(station.target) > .05) actor.group.position.copy(station.target);
      }
      actor.target.set(0, .09, companyEntrance(officePlan).z);
      actor.route = departureRoute(officePlan, actor.group.position).map(point => new THREE.Vector3(point.x, .09, point.z));
    }
    stage.dataset.roomCount = String(officePlan.rooms.length);
    stage.dataset.stageCount = String(stages.length);
    stage.dataset.entrance = JSON.stringify(companyEntrance(officePlan));
    stage.dataset.rooms = JSON.stringify(officePlan.rooms.map(room => ({ id: room.id, title: room.title, members: room.isControl ? board.members.filter(m => m.isRoot).map(m => String(m.id)) : room.members.map(m => String(m.id)), x: room.x, z: room.z, w: room.w, d: room.d, seatCount: room.seatCount, occupiedSeats: room.members.length })));
    renderRoomNavigation(officePlan.rooms);
    if (!previous) home();
    else {
      const shift = (grid.currentTop + grid.bottom - previous.top - previous.bottom) / 2;
      controls.target.z += shift; camera.position.z += shift;
      const offset = camera.position.clone().sub(controls.target), minimum = Math.hypot(floorWidth, grid.bottom - grid.currentTop);
      if (offset.length() < minimum) camera.position.copy(controls.target).add(offset.setLength(minimum));
      controls.update();
    }
    resize();
  }
  function renderRoomNavigation(stages) {
    const nav = document.getElementById('officeRooms'); if (!nav) return;
    nav.replaceChildren();
    if (!stages.length) { const note = document.createElement('span'); note.className = 'room-nav-empty'; note.textContent = '尚未添加工作环节'; nav.append(note); }
    stages.forEach((stageInfo, index) => {
      const button = document.createElement('button'); button.className = 'room-nav-item'; button.setAttribute('aria-pressed', 'false');
      button.style.setProperty('--room-color', '#' + rooms[stageInfo.id].color.toString(16).padStart(6, '0'));
      const number = document.createElement('span'); number.className = 'room-nav-number'; number.textContent = stageInfo.isControl ? '主' : String(index).padStart(2, '0');
      const title = document.createElement('strong'); title.textContent = stageInfo.title;
      const count = document.createElement('small'); count.dataset.roomId = stageInfo.id;
      button.append(number, title, count); button.title = '定位到 ' + stageInfo.title;
      button.addEventListener('click', () => {
        const room = rooms[stageInfo.id]; if (!room) return;
        nav.querySelectorAll('button').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
        controls.target.set(room.x, .3, room.z);
        const distance = Math.max(1, Math.hypot(floorWidth, grid.bottom - grid.currentTop) / 50);
        camera.position.copy(controls.target).add(new THREE.Vector3(26.5, 33, 34.4).multiplyScalar(distance));
        controls.update();
        const view = camera.matrixWorld.elements;
        const projectedW = Math.abs(view[0]) * room.w + Math.abs(view[2]) * room.d;
        const projectedH = Math.abs(view[4]) * room.w + Math.abs(view[6]) * room.d + Math.abs(view[5]) * 2.8;
        camera.zoom = THREE.MathUtils.clamp(Math.min(camera.right * 2 / (projectedW + 2), camera.top * 2 / (projectedH + 2)), controls.minZoom, controls.maxZoom);
        camera.updateProjectionMatrix(); controls.update(); needsFrame = true; if (paused) renderOnce();
      });
      nav.append(button);
    });
  }
  function updateRoomCounts() {
    for (const node of document.querySelectorAll('#officeRooms small[data-room-id]')) {
      const members = board.members.filter(m => isEmployed(m) && roomFor(m) === node.dataset.roomId);
      node.textContent = `${members.length} 位成员 · ${members.filter(m => m.status === 'working').length} 工作中`;
    }
    const summary = document.getElementById('officeSummary');
    if (summary) summary.textContent = `主控 + ${officePlan?.stageCount || 0} 个环节 · ${[...actors.values()].filter(a => !a.member.isRoot).length} 位子 agent`;
  }
  // Old break payloads may still exist on disk; cancel them without inventing a new room.
  function cancelLegacyCoffee(actor) {
    if (!actor) return;
    const hadBreak = actor.coffee || actor.coffeeRequest;
    actor.coffee = null; actor.coffeeRequest = null; actor.isDrinkingCoffee = false; actor.cup.visible = false;
    if (hadBreak && !actor.delivery) {
      if (reduced || paused || actor.member.isRoot) { actor.group.position.copy(actor.target); actor.route = []; }
      else actor.route = deliveryRoute(actor, actor.target, actor.group.scale.x, false, actor.slotKind);
    }
  }

  const submissionIds = new Set(), deliveryQueues = new Map();
  let submissionsInitialized = false, completedDeliveries = 0;
  stage.dataset.deliveryCount = '0'; stage.dataset.lastDelivery = '';
  stage.dataset.phoneCount = '0'; stage.dataset.pickupCount = '0';
  stage.dataset.rootHandoffCount = '0'; stage.dataset.rootReturnCount = '0';
  function ingestSubmissions(posts) {
    if (!Array.isArray(posts)) return;
    const initial = !submissionsInitialized; submissionsInitialized = true;
    for (const post of posts) {
      if (!post || post.id == null || submissionIds.has(String(post.id))) continue;
      submissionIds.add(String(post.id));
      if (initial || post.kind !== 'submission' || !post.submissionPath) continue;
      if (post.at && Number.isFinite(Date.parse(post.at)) && Date.now() - Date.parse(post.at) > 300000) continue;
      const sender = String(post.from), targets = [...new Set((Array.isArray(post.to) ? post.to : []).map(String))].filter(id => id !== sender && actors.has(id));
      // No avatar is fabricated for human posts or members outside this board.
      if (!actors.has(sender)) continue;
      const text = String(post.text || '');
      if (text.startsWith('[swarm:break coffee]')) {
        for (const id of new Set([sender, ...targets])) cancelLegacyCoffee(actors.get(id));
        continue;
      }
      if (!targets.length) continue;
      const queue = deliveryQueues.get(sender) || [];
      if (queue.length < 4) queue.push({ id: String(post.id), targets, text: String(post.text || '').slice(0, 160), expires: elapsed + 120 });
      deliveryQueues.set(sender, queue);
    }
    for (const id of deliveryQueues.keys()) if (!actors.has(id)) deliveryQueues.delete(id);
  }
  const insideCoordination = v => {
    const room = officePlan?.rooms[0];
    return !!room && v.z >= room.back && v.z <= room.back + room.d && Math.abs(v.x - room.x) <= room.w / 2;
  };
  function deliveryRoute(actor, destination, destinationScale, visiting = false, destinationKind = 'desk') {
    const atExecutive = actor.group.position.distanceTo(rootDesk.target) < .2;
    const toExecutive = destination.distanceTo(rootDesk.target) < .2;
    return workstationRoute(actor.group.position, destination, visiting,
      toExecutive ? 'executive' : destinationKind, atExecutive ? 'executive' : actor.slotKind, officePlan)
      .map(point => new THREE.Vector3(point.x, .09, point.z));
  }
  function returnFromDelivery(actor) {
    const delivery = actor.delivery; delivery.phase = 'return'; delivery.returnTarget = actor.target.clone();
    delivery.route = deliveryRoute(actor, actor.target, actor.group.scale.x, false, actor.slotKind); actor.document.visible = false;
  }
  function approachRecipient(actor) {
    const delivery = actor.delivery;
    while (delivery.index < delivery.targets.length && !actors.has(delivery.targets[delivery.index])) delivery.index++;
    if (delivery.index >= delivery.targets.length) { returnFromDelivery(actor); return; }
    const recipient = actors.get(delivery.targets[delivery.index]);
    delivery.phase = 'outbound'; delivery.recipient = recipient.id;
    delivery.route = deliveryRoute(actor, recipient.target, recipient.group.scale.x, true, recipient.slotKind);
  }
  function updateDelivery(actor, dt) {
    if (reduced) {
      if (actor.delivery) {
        const queue = deliveryQueues.get(actor.id) || [];
        if (queue.length < 4) queue.unshift({ id: actor.delivery.id, targets: actor.delivery.targets.slice(actor.delivery.index), text: actor.delivery.text, expires: actor.delivery.expires });
        deliveryQueues.set(actor.id, queue); actor.delivery = null; actor.document.visible = false;
        actor.group.position.copy(actor.target); actor.route = [];
      }
      return;
    }
    if (paused || dt <= 0) return;
    if (!actor.delivery) {
      const queue = deliveryQueues.get(actor.id);
      while (queue?.length && queue[0].expires < elapsed) queue.shift();
      if (!queue?.length || actor.route.length || actor.coffee) return;
      actor.delivery = { ...queue.shift(), index: 0, phase: 'outbound', route: [], handed: 0 };
      approachRecipient(actor);
    }
    const delivery = actor.delivery;
    if (delivery.phase === 'return' && delivery.returnTarget.distanceTo(actor.target) > .05) returnFromDelivery(actor);
    if (!delivery.route.length && delivery.phase === 'outbound') {
      const recipient = actors.get(delivery.recipient);
      if (!recipient) { delivery.index++; approachRecipient(actor); }
      else if (actor.group.position.distanceTo(recipient.target) > 2.2) {
        delivery.route = deliveryRoute(actor, recipient.target, 1, true, recipient.slotKind);
      } else { delivery.phase = 'handoff'; delivery.hold = 0; }
    }
    if (delivery.phase === 'handoff') {
      const recipient = actors.get(delivery.recipient);
      if (!recipient) { delivery.index++; approachRecipient(actor); }
      else {
        delivery.hold += dt;
        if (delivery.hold >= 1.1) {
          delivery.handed++;
          stage.dataset.deskHandoffCount = String(Number(stage.dataset.deskHandoffCount || 0) + 1);
          stage.dataset.lastDeskHandoff = JSON.stringify({ id: delivery.id, from: actor.id, to: recipient.id, room: recipient.room, desk: [recipient.target.x, recipient.target.z] });
          if (actor.member.isRoot) { stage.dataset.rootHandoffCount = String(Number(stage.dataset.rootHandoffCount) + 1); stage.dataset.lastRootHandoff = delivery.id; }
          delivery.index++;
          if (delivery.index < delivery.targets.length) approachRecipient(actor); else returnFromDelivery(actor);
        }
      }
    } else if (delivery.phase === 'return' && !delivery.route.length) {
      delivery.phase = 'settling'; actor.route = [];
    } else if (delivery.phase === 'settling') {
      if (actor.group.position.distanceTo(actor.target) > .05) { returnFromDelivery(actor); return; }
      const sleepingStatus = !actor.member.isRoot && actor.slotKind === 'desk' && isDormant(actor.member);
      const seatedStatus = actor.slotKind !== 'queue' && !sleepingStatus && (actor.member.status === 'working' || ['waiting', 'completed', 'stopped'].includes(actor.member.status));
      if (sleepingStatus ? actor.isSleeping : !seatedStatus || actor.seated > .92) {
        if (delivery.handed) { stage.dataset.deliveryCount = String(++completedDeliveries); stage.dataset.lastDelivery = delivery.id; }
        if (actor.member.isRoot) { stage.dataset.rootReturnCount = String(Number(stage.dataset.rootReturnCount) + 1); stage.dataset.lastRootReturn = delivery.id; }
        actor.delivery = null; actor.document.visible = false;
      }
    }
  }

  function makeActor(member) {
    const seed = hash(member.id);
    const role = member.isRoot || member.role === 'coordinator' ? 'coordinator' : member.role || 'worker';
    const jacket = role === 'coordinator' ? 0x20c9a6 : role === 'verifier' ? 0xffb347 : [0x7a7cff, 0x45a8ff, 0xc17bff][seed % 3];
    const skin = [0xf0c8a0, 0xd9a277, 0xb67d5b, 0xe7b990, 0x8e624c][(seed >>> 3) % 5];
    const hair = [0x3c3732, 0x6b4b36, 0xc49b63, 0x283c42, 0x806153][(seed >>> 7) % 5];
    const group = new THREE.Group(); actorGroup.add(group);
    const body = new THREE.Group(); group.add(body);
    box(body, 0, .77, 0, .49, .57, .29, jacket);
        box(body, 0, .75, -.153, .065, .46, .022, 0xdde1cd);
    box(body, 0, .98, -.15, .26, .07, .04, 0xffffff);
    if (role === 'coordinator') box(body, 0, .82, -.16, .07, .34, .02, 0xd23c4e);
    box(body, 0, .5, 0, .51, .07, .31, 0x1a1f2b); box(body, 0, .5, -.16, .08, .06, .02, 0xd9c27a, false);
    box(body, .13, .85, -.165, .12, .17, .015, 0xffffff, false); box(body, .13, .91, -.172, .1, .05, .01, role === 'verifier' ? 0xffb347 : 0x45b6ff, false);
    box(body, 0, 1.08, 0, .14, .14, .16, skin);
    const head = new THREE.Group(); head.position.set(0, 1.32, 0); body.add(head);
    box(head, 0, 0, 0, .48, .47, .41, skin);
    box(head, 0, .25, .025, .53, .15, .46, hair);
    box(head, -.23, .09, .08, .08, .29, .35, hair);
    if (seed % 2) box(head, .23, .11, .12, .09, .25, .25, hair);
        box(head, -.255, -.02, 0, .05, .12, .1, skin); box(head, .255, -.02, 0, .05, .12, .1, skin);
    const hairStyle = (seed >>> 11) % 3;
    if (hairStyle === 1) { box(head, 0, -.08, .2, .52, .55, .1, hair); box(head, -.27, -.1, .08, .06, .4, .3, hair); box(head, .27, -.1, .08, .06, .4, .3, hair); }
    else if (hairStyle === 2) { box(head, 0, .4, .02, .22, .16, .22, hair); box(head, 0, .24, .2, .5, .2, .12, hair); }
    else box(head, 0, .12, .22, .5, .38, .06, hair);
    box(head, -.115, .015, -.214, .058, .061, .021, 0x253437, false);
    box(head, .115, .015, -.214, .058, .061, .021, 0x253437, false);
    box(head, 0, -.115, -.216, .12, .027, .02, 0xb66f60, false);
    if (role === 'coordinator') {
      box(head, 0, .36, 0, .55, .12, .47, 0xe6ca7a);
      box(head, 0, .32, -.28, .57, .065, .17, 0xe6ca7a);
    } else if (role === 'verifier') {
      box(head, -.115, .015, -.232, .18, .14, .035, 0x394d52);
      box(head, .115, .015, -.232, .18, .14, .035, 0x394d52);
      box(head, 0, .025, -.233, .09, .025, .034, 0x394d52);
      box(head, -.115, .03, -.253, .11, .075, .018, 0x9dc5b8, false);
      box(head, .115, .03, -.253, .11, .075, .018, 0x9dc5b8, false);
    } else {
      box(head, -.29, .01, 0, .1, .22, .23, 0x374e5b);
      box(head, .29, .01, 0, .1, .22, .23, 0x374e5b);
      box(head, 0, .35, .02, .57, .065, .11, 0x374e5b);
    }
    const elbows = [], knees = [], shins = [], feet = [];
    const arms = [-1, 1].map((side) => {
      const pivot = new THREE.Group(); pivot.position.set(side * .32, .96, 0); body.add(pivot);
      box(pivot, 0, -.12, 0, .18, .26, .24, jacket);
      const elbow = new THREE.Group(); elbow.position.y = -.25; pivot.add(elbow); elbows.push(elbow);
      box(elbow, 0, -.105, 0, .16, .23, .19, jacket);
      box(elbow, 0, -.25, 0, .17, .13, .2, skin); return pivot;
    });
    const legs = [-1, 1].map((side) => {
      const pivot = new THREE.Group(); pivot.position.set(side * .135, .51, 0); body.add(pivot);
      box(pivot, 0, -.13, 0, .19, .27, .23, 0x27324a);
      const knee = new THREE.Group(); knee.position.y = -.27; pivot.add(knee); knees.push(knee);
      shins.push(box(knee, 0, -.09, 0, .18, .2, .22, 0x27324a));
      feet.push(box(knee, 0, -.2, -.045, .22, .12, .33, 0xf2f2f2)); return pivot;
    });
    const cup = new THREE.Group(); cup.position.set(0, -.27, -.11); elbows[1].add(cup); cup.visible = false;
    const documentFolder = new THREE.Group(); documentFolder.position.set(0, -.25, -.13); elbows[0].add(documentFolder); documentFolder.visible = false;
    box(documentFolder, 0, 0, 0, .43, .035, .55, 0xebddba);
    box(documentFolder, 0, .027, -.035, .35, .025, .43, 0xfffcf0);
    for (let i = 0; i < 3; i++) box(documentFolder, 0, .044, -.14 + i * .09, .24, .008, .017, 0x8ba2ab, false);
    const ring = new THREE.Mesh(new THREE.RingGeometry(.49, .62, 4), new THREE.MeshBasicMaterial({ color: colorByStatus[member.status] || 0x9eafbd, transparent: true, opacity: .85, side: THREE.DoubleSide, depthWrite: false }));
    ring.rotation.x = -Math.PI / 2; ring.rotation.z = Math.PI / 4; ring.position.y = .08; group.add(ring);
    const select = new THREE.Mesh(new THREE.RingGeometry(.67, .77, 4), new THREE.MeshBasicMaterial({ color: 0xffe49b, transparent: true, opacity: 1, side: THREE.DoubleSide, depthWrite: false }));
    select.rotation.x = -Math.PI / 2; select.rotation.z = Math.PI / 4; select.position.y = .09; select.visible = false; group.add(select);
    const alert = new THREE.Group(); alert.position.set(0, 2.04, 0); group.add(alert); alert.visible = false;
    box(alert, 0, 0, 0, .27, .38, .12, 0xf49b89); box(alert, 0, .045, -.069, .055, .16, .02, 0x573d3c, false); box(alert, 0, -.1, -.069, .055, .045, .02, 0x573d3c, false);
    group.traverse((o) => { if (o.isMesh) o.userData.memberId = String(member.id); });
    const label = document.createElement('button'); label.className = 'office-person-label';
    const name = document.createElement('strong'), detail = document.createElement('small'); label.append(name, detail); labels.append(label);
    const sleepLabel = document.createElement('span'); sleepLabel.className = 'office-sleep-label'; sleepLabel.textContent = 'zzz'; sleepLabel.hidden = true; sleepLabel.setAttribute('aria-hidden', 'true'); labels.append(sleepLabel); sleepLabels.set(String(member.id), sleepLabel);
    const waitLabel = document.createElement('span'); waitLabel.className = 'office-wait-label'; waitLabel.hidden = true; waitLabel.setAttribute('role', 'img'); waitLabel.setAttribute('aria-label', '等待中，坐在个人工位等候'); labels.append(waitLabel); waitLabels.set(String(member.id), waitLabel);
    const alertLabel = document.createElement('span'); alertLabel.className = 'office-alert-label'; alertLabel.textContent = '!'; alertLabel.hidden = true; alertLabel.setAttribute('role', 'img'); alertLabel.setAttribute('aria-label', '需要关注'); labels.append(alertLabel); alertLabels.set(String(member.id), alertLabel);
    label.addEventListener('click', (event) => { event.stopPropagation(); selectMember(String(member.id), false); });
    label.setAttribute('aria-describedby', 'officeTaskTooltip');
    const enter = () => { hoveredId = String(member.id); needsFrame = true; };
    const leave = () => { if (hoveredId === String(member.id)) hoveredId = null; needsFrame = true; };
    label.addEventListener('pointerenter', enter); label.addEventListener('pointerleave', leave);
    label.addEventListener('focus', enter); label.addEventListener('blur', leave);
    const phone = new THREE.Group(); head.add(phone); phone.position.set(.25, -.06, 0); box(phone, 0, 0, 0, .12, .3, .09, 0x203b48); box(phone, .065, .02, 0, .015, .19, .06, 0xa6dbcf); phone.visible = false;
    return { id: String(member.id), group, body, head, phone, arms, elbows, legs, knees, shins, feet, cup, document: documentFolder, ring, select, alert, label, name, detail, member, seed, room: null, route: [], target: new THREE.Vector3(), changedAt: elapsed, seated: 0 };
  }

  function disposeActor(actor) {
    actor.group.removeFromParent(); actor.label.remove();
    sleepLabels.get(actor.id)?.remove(); sleepLabels.delete(actor.id); waitLabels.get(actor.id)?.remove(); waitLabels.delete(actor.id);
    alertLabels.get(actor.id)?.remove(); alertLabels.delete(actor.id);
    actor.ring.geometry.dispose(); actor.ring.material.dispose(); actor.select.geometry.dispose(); actor.select.material.dispose();
  }
  function beginArrival(actor) {
    actor.lifecycle = 'arriving'; actor.label.dataset.lifecycle = 'arriving';
    const entrance = companyEntrance(officePlan);
    actor.group.position.set(entrance.x, .09, entrance.z);
    actor.seated = 0; actor.sleepBlend = 0;
    actor.route = arrivalRoute(officePlan, actor.target).map(point => new THREE.Vector3(point.x, .09, point.z));
    stage.dataset.recruitmentCount = String(Number(stage.dataset.recruitmentCount) + 1);
  }
  function beginDeparture(actor) {
    actors.delete(actor.id); departingActors.set(actor.id, actor);
    actor.lifecycle = 'leaving'; actor.label.dataset.lifecycle = 'leaving';
    actor.delivery = null; actor.document.visible = false; actor.coffee = null; actor.coffeeRequest = null;
    actor.select.visible = false; actor.label.classList.remove('selected');
    deliveryQueues.delete(actor.id);
    const entrance = companyEntrance(officePlan);
    actor.target.set(entrance.x, .09, entrance.z);
    actor.route = departureRoute(officePlan, actor.group.position).map(point => new THREE.Vector3(point.x, .09, point.z));
    stage.dataset.dismissalCount = String(Number(stage.dataset.dismissalCount) + 1);
  }
  function finishDeparture(actor) {
    departingActors.delete(actor.id); disposeActor(actor);
    personalStations.delete(actor.id);
    for (const slots of reservations.values()) slots.delete(actor.id);
    stage.dataset.departureCount = String(Number(stage.dataset.departureCount) + 1);
    stage.dataset.lastDeparture = actor.id;
    if (hoveredId === actor.id) hoveredId = null;
    reservePersonalMembers(); updateRoomCounts();
  }
  function advanceEmployment() {
    for (const actor of actors.values()) if (actor.lifecycle === 'arriving' && !actor.route.length) {
      actor.lifecycle = null; actor.label.dataset.lifecycle = '';
      stage.dataset.hiredCount = String(Number(stage.dataset.hiredCount) + 1);
      stage.dataset.lastHire = actor.id;
    }
    for (const actor of departingActors.values()) if (!actor.route.length) finishDeparture(actor);
  }
  function finishReducedEmployment() {
    for (const actor of actors.values()) if (actor.lifecycle === 'arriving') { actor.group.position.copy(actor.target); actor.route = []; }
    for (const actor of departingActors.values()) actor.route = [];
    advanceEmployment();
  }
  function updateEmploymentDisplay() {
    const arriving = [...actors.values()].filter(actor => actor.lifecycle === 'arriving').length;
    stage.dataset.arrivingCount = String(arriving); stage.dataset.departingCount = String(departingActors.size);
    stage.dataset.agentCount = String(actors.size); stage.dataset.visibleAgentCount = String(actors.size + departingActors.size);
    const note = document.getElementById('officeEmployment');
    const text = arriving || departingActors.size ? `${arriving} 位新同事入职中 · ${departingActors.size} 位成员离职中` : `本次招聘 ${stage.dataset.recruitmentCount} 位 · 已离场 ${stage.dataset.departureCount} 位`;
    if (note && note.textContent !== text) note.textContent = text;
  }
  function deselectMember() {
    if (selectedId == null) return;
    selectedId = null;
    actors.forEach(a => { a.select.visible = false; a.label.classList.remove('selected'); });
    needsFrame = true; if (paused) renderOnce();
    window.dispatchEvent(new CustomEvent('swarm-select-member', { detail: { id: null } }));
  }
  function selectMember(id, focus) {
    const actor = actors.get(id); if (!actor) return;
    selectedId = id;
    actors.forEach((a) => { a.select.visible = a.id === id; a.label.classList.toggle('selected', a.id === id); });
    if (focus) {
      controls.target.set(actor.group.position.x, .7, actor.group.position.z);
      camera.position.copy(controls.target).add(new THREE.Vector3(20, 24, 26));
      camera.zoom = Math.max(camera.zoom, 1.4); camera.updateProjectionMatrix(); controls.update();
    }
    needsFrame = true;
    if (!focus) window.dispatchEvent(new CustomEvent('swarm-select-member', { detail: { id } }));
    if (!active) renderOnce();
  }
  function syncState(next) {
    if (!next || !Array.isArray(next.members)) return;
    if (liveAudit) liveAudit.beforeSync();
    const initial = !membersInitialized;
    const recruits = [];
    board = next;
    const seen = new Set();
    for (const member of next.members) {
      if (member.id === undefined || member.id === null) continue;
      if (!isEmployed(member)) continue;
      const id = String(member.id); if (seen.has(id)) continue; seen.add(id);
      let actor = actors.get(id), returning = false;
      if (!actor && departingActors.has(id)) {
        actor = departingActors.get(id); departingActors.delete(id); actors.set(id, actor); returning = true;
        actor.lifecycle = null; actor.label.dataset.lifecycle = ''; actor.route = [];
      }
      const newlyHired = !actor || returning;
      if (actor && (actor.member.role !== member.role || !!actor.member.isRoot !== !!member.isRoot)) { disposeActor(actor); actors.delete(id); actor = null; }
      if (!actor) { actor = makeActor(member); actors.set(id, actor); }
      if (newlyHired && !initial && !member.isRoot) recruits.push(actor);
      if (actor.member.status !== member.status) actor.changedAt = elapsed;
      actor.member = member;
      const fullName = member.nickname || (member.isRoot ? '协调者' : member.name) || id;
      const nameChars = Array.from(String(fullName));
      actor.shortName = nameChars.length > 10 ? nameChars.slice(0, 9).join('') + '…' : String(fullName);
      // updateLabels owns the displayed text; telemetry refreshes must not flash a nickname.
      actor.detail.textContent = '';
      actor.detail.setAttribute('aria-hidden', 'true');
      actor.label.dataset.status = member.status || '';
      actor.label.dataset.fullName = String(fullName);
      actor.label.removeAttribute('title');
      actor.label.setAttribute('aria-label', `${fullName}，${statusNames[member.status] || '状态未知'}，点击查看详情`);
      actor.ring.material.color.setHex(colorByStatus[member.status] || 0x9eafbd);
      actor.alert.visible = false; // the error state is shown by the DOM bubble in updateLabels
      actor.cup.visible = false;
      actor.select.visible = selectedId === id;
    }
    for (const [id, actor] of actors) if (!seen.has(id)) {
      if (actor.member.isRoot) { disposeActor(actor); actors.delete(id); }
      else beginDeparture(actor);
      if (selectedId === id) selectedId = null;
    }
    reservePersonalMembers();
    for (const actor of actors.values()) {
      const station = actor.member.isRoot ? (rootIdle(actor.member) ? rootRest : rootDesk) : actor.homeStation;
      const target = station.target;
      if (actor.target.distanceTo(target) > .05 || actor.room === null) {
        if (actor.room === null || reduced) { actor.group.position.copy(target); actor.route = []; }
        else {
          const direct = actor.member.isRoot && !actor.delivery ? controlTransitionRoute(officePlan, actor.group.position, target) : null;
          actor.route = direct ? direct.map(point => new THREE.Vector3(point.x, .09, point.z)) : deliveryRoute(actor, target, station.scale, false, station.kind);
        }
        actor.target.copy(target);
      }
      actor.room = roomFor(actor.member); actor.slotKind = station.kind;
      actor.group.scale.setScalar(station.scale);
      if (reduced || paused) animateActor(actor, 0);
    }

    for (const actor of recruits) beginArrival(actor);
    if (reduced) finishReducedEmployment();
    if (next.runId || next.updatedAt || next.members.length) membersInitialized = true;
    updateRoomCounts();
    stage.dataset.agentCount = String(actors.size);
    empty.style.display = actors.size || departingActors.size ? 'none' : '';
    say(`主控 + ${officePlan?.stageCount || 0} 个环节 · 文件送达收件人工位 · 点击成员查看详情`);
    ingestSubmissions(next.posts);
    if (liveAudit) liveAudit.sync();
    rebuildEdges(); needsFrame = true; if (!active || paused) renderOnce();
  }
  function rebuildEdges() {
    for (const child of [...edgeGroup.children]) { edgeGroup.remove(child); child.geometry.dispose(); child.material.dispose(); }
    const linkKeys = new Set();
    for (const edge of board.edges || []) {
      const source = String(edge.source), target = String(edge.target);
      if (source === target || !actors.has(source) || !actors.has(target)) continue;
      const key = `${source}>${target}:${edge.kind || ''}`; if (linkKeys.has(key)) continue; linkKeys.add(key);
      const geometry = new THREE.BufferGeometry(); geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(27), 3));
      const line = new THREE.Line(geometry, new THREE.LineBasicMaterial({ color: edge.kind === 'message' ? 0xd9ba7b : 0x82c5c2, transparent: true, opacity: .42, depthWrite: false }));
      line.userData = { source, target }; line.frustumCulled = false; edgeGroup.add(line);
    }
    updateEdges();
  }
  function updateEdges() {
    edgeGroup.visible = !!document.getElementById('officeLinks')?.checked;
    if (!edgeGroup.visible) return;
    for (const line of edgeGroup.children) {
      const a = actors.get(line.userData.source), b = actors.get(line.userData.target); if (!a || !b) continue;
      const p = line.geometry.attributes.position;
      for (let i = 0; i <= 8; i++) { const t = i / 8; p.setXYZ(i, THREE.MathUtils.lerp(a.group.position.x, b.group.position.x, t), 1.8 + Math.sin(t * Math.PI) * 1.4, THREE.MathUtils.lerp(a.group.position.z, b.group.position.z, t)); }
      p.needsUpdate = true;
    }
  }
  function animateActor(actor, dt) {
    cancelLegacyCoffee(actor); if (!actor.lifecycle) updateDelivery(actor, dt);
    actor.sleepBlend ??= 0;
    if (actor.member.isRoot) updateTelevision();
    const delivery = actor.delivery;
    const delivering = !!actor.lifecycle || !!delivery && delivery.phase !== 'settling';
    const route = delivery ? delivery.route : actor.route;
    const moving = route.length > 0;
    const besideExecutiveDesk = actor.member.isRoot && insideCoordination(actor.group.position)
      && Math.abs(actor.group.position.z - rootDesk.target.z) < .12
      && actor.group.position.x < rootDesk.target.x + 2;
    const nearExecutiveChair = besideExecutiveDesk || (actor.member.isRoot && actor.group.position.distanceTo(rootRest.target) < .9);
    const t = elapsed + actor.seed % 100;
    const status = actor.member.status;
    if (moving && !reduced && !paused && actor.seated < .06 && actor.sleepBlend < .06) {
      const waypoint = route[0];
      const delta = waypoint.clone().sub(actor.group.position);
      const distance = delta.length();
      if (distance < dt * 2.6 + .025) { actor.group.position.copy(waypoint); route.shift(); }
      else { actor.group.position.addScaledVector(delta, dt * 2.6 / distance); actor.group.rotation.y = Math.atan2(-delta.x, -delta.z); }
    } else {
      const recipient = delivery?.phase === 'handoff' ? actors.get(delivery.recipient) : null;
      const facing = recipient ? Math.atan2(actor.group.position.x - recipient.target.x, actor.group.position.z - recipient.target.z) : 0;
      actor.group.rotation.y = reduced || paused ? facing : THREE.MathUtils.lerp(actor.group.rotation.y, facing, Math.min(1, dt * 8));
    }
    actor.body.position.y = 0; actor.body.rotation.set(0, 0, 0); actor.head.rotation.set(0, 0, 0);
    actor.arms.forEach(a => a.rotation.set(0, 0, 0)); actor.elbows.forEach(a => a.rotation.set(0, 0, 0));
    actor.legs.forEach(l => l.rotation.set(0, 0, 0)); actor.knees.forEach(l => l.rotation.set(0, 0, 0));
    const tvRest = rootIdle(actor.member) && actor.slotKind === 'tv';
    const relaxing = tvRest;
    const sleeping = !moving && !delivering && !actor.coffee && actor.slotKind === 'desk' && isDormant(actor.member);
    const sitting = !moving && !delivering && !sleeping && actor.slotKind !== 'queue' && (['working', 'waiting'].includes(status) || relaxing);
    const drinking = false;
    actor.cup.visible = drinking;
    actor.seated = reduced || paused ? Number(sitting) : THREE.MathUtils.damp(actor.seated, Number(sitting), 12, dt);
    const seat = actor.seated;
    actor.body.position.y = -.03 * seat + (moving && nearExecutiveChair && seat < .06 ? .07 : 0);
    actor.legs.forEach(l => { l.rotation.x = Math.PI / 2 * seat; });
    actor.knees.forEach(l => { l.rotation.x = -Math.PI / 2 * seat; });
    actor.shins.forEach(l => { l.position.y = -.09 - .11 * seat; l.scale.y = .2 + .22 * seat; });
    actor.feet.forEach(l => { l.position.y = -.2 - .22 * seat; });
    if (sitting || seat > .01) {
      actor.arms.forEach(a => { a.rotation.x = (relaxing ? .2 : 1.15) * seat; });
      actor.elbows.forEach(a => { a.rotation.x = (relaxing ? 1 : .4) * seat; });
      actor.head.rotation.x = (relaxing ? 0 : -.07) * seat;
      actor.body.rotation.x = (relaxing ? 0 : -.03) * seat;
    }
    if (drinking) {
      const sip = reduced || paused ? 0 : Math.pow(.5 + .5 * Math.sin(t * .65), 6);
      actor.arms[1].rotation.x = .4 + sip * .6;
      actor.elbows[1].rotation.x = 1.25 + sip * .65;
      actor.cup.rotation.x = -actor.arms[1].rotation.x - actor.elbows[1].rotation.x;
    }
    actor.sleepBlend = reduced || paused ? Number(sleeping) : THREE.MathUtils.damp(actor.sleepBlend, Number(sleeping), 9, dt);
    const sleep = actor.sleepBlend;
    // Lean forward around the hip (not the floor origin) so the torso never sinks into the chair or desk edge.
    const lean = .84 * sleep;
    actor.body.rotation.x = -lean;
    actor.head.rotation.x = -.1 * sleep; actor.head.rotation.z = .3 * sleep * (actor.seed % 2 ? 1 : -1);
    actor.body.position.x = 0;
    actor.body.position.y = actor.body.position.y * (1 - sleep) + (.5 * (1 - Math.cos(lean)) + .03 * sleep);
    actor.body.position.z = .5 * Math.sin(lean) + .1 * sleep;
    actor.legs.forEach(l => { l.rotation.x = THREE.MathUtils.lerp(l.rotation.x, Math.PI / 2, sleep); }); actor.knees.forEach(l => { l.rotation.x = THREE.MathUtils.lerp(l.rotation.x, -Math.PI / 2, sleep); });
    if (sleep > .01) {
      actor.arms.forEach(a => { a.rotation.x = THREE.MathUtils.lerp(a.rotation.x, 2.41, sleep); });
      actor.elbows.forEach(a => { a.rotation.x = THREE.MathUtils.lerp(a.rotation.x, .12, sleep); });
      actor.shins.forEach(l => { l.position.y = -.2; l.scale.y = .42; }); actor.feet.forEach(l => { l.position.y = -.42; });
      if (!reduced && !paused) actor.body.position.y += Math.sin(t * 1.4) * .008 * sleep;
      actor.cup.visible = false;
    }
    actor.isSleeping = sleeping && sleep > .92 && actor.group.position.distanceTo(actor.target) < .05;
    actor.isWaiting = !actor.member.isRoot && status === 'waiting' && sitting && seat > .92 && actor.group.position.distanceTo(actor.target) < .05;
    actor.isDrinkingCoffee = drinking;
    actor.isCalling = false;
    actor.phone.visible = !!actor.isCalling;
    if (actor.isCalling) { actor.arms[1].rotation.x = .3; actor.elbows[1].rotation.x = 2.1; }
    actor.isWatchingTV = tvRest && sitting && seat > .92 && actor.group.position.distanceTo(actor.target) < .05 && Math.abs(Math.atan2(Math.sin(actor.group.rotation.y), Math.cos(actor.group.rotation.y))) < .08;
    actor.document.visible = !!delivery && actor.seated < .2 && actor.sleepBlend < .2 && ['outbound', 'handoff'].includes(delivery.phase);
    if (delivering && actor.seated < .2) {
      actor.cup.visible = false;
      const handing = delivery?.phase === 'handoff';
      actor.arms[0].rotation.x = handing ? .95 : .35;
      actor.elbows[0].rotation.x = handing ? .55 : 1.15;
      actor.document.rotation.x = -actor.arms[0].rotation.x - actor.elbows[0].rotation.x;
    }
    if (reduced || paused || actor.isSleeping || (status === 'stopped' && !delivering)) return;
    if (moving) {
      // A short stand-up transition completes before the walking pose takes over.
      const stride = 1 - seat;
      actor.legs[0].rotation.x += Math.sin(t * 9) * .35 * stride; actor.legs[1].rotation.x -= Math.sin(t * 9) * .35 * stride;
      if (!delivering) actor.arms[0].rotation.x -= Math.sin(t * 9) * .22 * stride;
      actor.arms[1].rotation.x += Math.sin(t * 9) * .22 * stride;
      actor.body.position.y += Math.abs(Math.sin(t * 9)) * .025 * stride;
    } else if (status === 'working' && !delivering && actor.slotKind !== 'queue') {
      actor.elbows[0].rotation.x += Math.sin(t * 12) * .035; actor.elbows[1].rotation.x += Math.sin(t * 12 + Math.PI) * .035;
    } else if (status === 'error' && !delivering) {
      actor.arms[0].rotation.z = .22; actor.arms[1].rotation.z = -.22; actor.head.rotation.z = Math.sin(t * 1.8) * .08;
    }
  }

  function updateLabels() {
    const occupied = [];
    const priority = actor => Number(actor.id === hoveredId) * 3 + Number(actor.id === selectedId) * 2;
    const sorted = [...actors.values(), ...departingActors.values()].sort((a, b) => priority(b) - priority(a) || a.id.localeCompare(b.id));
    taskTooltip.hidden = true;
    for (const actor of sorted) {
      const sleepLabel = sleepLabels.get(actor.id);
      if (sleepLabel) {
        sleepLabel.hidden = true;
        if (actor.isSleeping && actor.id !== hoveredId && actor.id !== selectedId) {
          actor.head.getWorldPosition(projected); projected.y += .6 * actor.group.scale.x; projected.project(camera);
          const sx = (projected.x * .5 + .5) * width, sy = (-projected.y * .5 + .5) * height;
          if (projected.z >= -1 && projected.z <= 1 && sx > 12 && sx < width - 12 && sy > 20 && sy < height) {
            sleepLabel.hidden = false; sleepLabel.style.left = `${Math.round(sx)}px`; sleepLabel.style.top = `${Math.round(sy - 4)}px`;
          }
        }
      }
      const waitLabel = waitLabels.get(actor.id);
      if (waitLabel) {
        waitLabel.hidden = true;
        if (actor.isWaiting && actor.id !== hoveredId && actor.id !== selectedId) {
          actor.head.getWorldPosition(projected); projected.y += .6 * actor.group.scale.x; projected.project(camera);
          const sx = (projected.x * .5 + .5) * width, sy = (-projected.y * .5 + .5) * height;
          if (projected.z >= -1 && projected.z <= 1 && sx > 12 && sx < width - 12 && sy > 20 && sy < height) {
            waitLabel.hidden = false; waitLabel.style.left = `${Math.round(sx)}px`; waitLabel.style.top = `${Math.round(sy - 4)}px`;
          }
        }
      }
      const alertLabel = alertLabels.get(actor.id);
      if (alertLabel) {
        alertLabel.hidden = true;
        if (actor.member.status === 'error' && !actor.lifecycle && actor.id !== hoveredId && actor.id !== selectedId) {
          actor.head.getWorldPosition(projected); projected.y += .6 * actor.group.scale.x; projected.project(camera);
          const sx = (projected.x * .5 + .5) * width, sy = (-projected.y * .5 + .5) * height;
          if (projected.z >= -1 && projected.z <= 1 && sx > 12 && sx < width - 12 && sy > 20 && sy < height) {
            alertLabel.hidden = false; alertLabel.style.left = `${Math.round(sx)}px`; alertLabel.style.top = `${Math.round(sy - 4)}px`;
          }
        }
      }
      const focused = actor.id === hoveredId || actor.id === selectedId;
      const busy = !actor.lifecycle && actor.member.status === 'working';
      const labelText = actor.lifecycle === 'arriving' ? '入职中' : actor.lifecycle === 'leaving' ? '离职中' : busy && !focused ? '繁忙中' : actor.shortName;
      if (actor.name.textContent !== labelText) actor.name.textContent = labelText;
      actor.label.dataset.busy = String(busy);
      if (!busy && !focused && !actor.lifecycle) { actor.label.style.display = 'none'; continue; }
      // Anchor to the actual head, including seated pose. Never stack labels upward.
      actor.head.getWorldPosition(projected); projected.y += .46 * actor.group.scale.x;
      projected.project(camera);
      const x = (projected.x * .5 + .5) * width, anchorY = (-projected.y * .5 + .5) * height;
      const visible = projected.z >= -1 && projected.z <= 1 && x >= 0 && x <= width && anchorY > 0 && anchorY < height;
      actor.label.style.display = visible ? '' : 'none'; if (!visible) continue;
      // Dimensions stay fixed across busy/name hover and collision hiding.
      const labelWidth = actor.label.offsetWidth || 82;
      const labelHeight = actor.label.offsetHeight || 25;
      const left = Math.max(labelWidth / 2 + 3, Math.min(width - labelWidth / 2 - 3, x));
      const y = anchorY - 8;
      const crowded = occupied.some(r => Math.abs(r.x - left) < (r.w + labelWidth) / 2 + 3 && Math.abs(r.y - y) < Math.max(r.h, labelHeight) + 4);
      if (crowded || y - labelHeight < 3 || y > height - 3) { actor.label.style.visibility = 'hidden'; continue; }
      actor.label.style.visibility = 'visible';
      occupied.push({x:left, y, w:labelWidth, h:labelHeight});
      // Ignore subpixel pose noise while keeping movement/camera tracking continuous.
      const previous = actor.labelScreen;
      if (!previous || Math.abs(previous.x - left) > .6 || Math.abs(previous.y - y) > .6) actor.labelScreen = { x: left, y };
      actor.label.style.left = `${actor.labelScreen.x.toFixed(2)}px`;
      actor.label.style.top = `${actor.labelScreen.y.toFixed(2)}px`;
      actor.label.dataset.anchorY = anchorY.toFixed(2);
      actor.label.dataset.offsetY = (actor.labelScreen.y - anchorY).toFixed(2);
      actor.label.style.zIndex = actor.id === selectedId ? '6' : actor.id === hoveredId ? '5' : '2';
      actor.label.classList.toggle('hovered', actor.id === hoveredId);
      if (actor.id === hoveredId) {
        tooltipName.textContent = `${actor.label.dataset.fullName} · ${busy ? '繁忙中' : statusNames[actor.member.status] || '状态未知'}`;
        const task = actor.member.brief || actor.member.currentTask || '暂未提供任务说明';
        tooltipTask.textContent = String(task).slice(0, 180) + (String(task).length > 180 ? '…' : '');
        taskTooltip.hidden = false;
        const nameRect = actor.label.getBoundingClientRect();
        const available = nameRect.top - 16;
        // Keep the whole card above the name; never flip it onto the character.
        taskTooltip.style.maxHeight = `${Math.max(0, available)}px`;
        const half = taskTooltip.offsetWidth / 2;
        taskTooltip.style.left = `${Math.max(half + 8, Math.min(window.innerWidth - half - 8, nameRect.left + nameRect.width / 2))}px`;
        taskTooltip.style.top = `${Math.max(8, nameRect.top - taskTooltip.offsetHeight - 8)}px`;
        if (available < 48) taskTooltip.hidden = true;
      }
    }
  }
  // Strictly opt-in, read-only measurements of real actor and DOM frames.
  const auditParams = new URLSearchParams(location.search);
  const liveAudit = auditParams.get('audit') === '1' ? (() => {
    const excluded = new Set((auditParams.get('exclude') || '').split(',').filter(Boolean));
    const records = new Map(), details = [];
    const report = { version: 2, startedAt: new Date().toISOString(), frames: 0, syncs: 0,
      excluded: [...excluded], root: { tvFrames: 0, tvVisits: 0 }, participants: {}, nonparticipants: {},
      meetingFrames: 0, meetingVisits: 0, deliveryFrames: 0, completedDeliveries: 0,
      labels: { stableSamples: 0, sizeChanges: 0, anchorChanges: 0, wrongNameSamples: 0, syncNameFlashes: 0 }, details };
    let lastCamera = null, lastFlush = -Infinity;
    let beforeNames = new Map();
    const xyz = v => [v.x, v.y, v.z];
    const difference = (a, b, epsilon = .0001) => a.some((v, i) => Math.abs(v - b[i]) > epsilon);
    const anomaly = (kind, id, data = {}) => { if (details.length < 40) details.push({ frame: report.frames, kind, id, ...data }); };
    const actorRecord = a => {
      if (!records.has(a.id)) records.set(a.id, { sleepAt: null, baseline: null, previous: null, tv: false, stableFrames: 0 });
      return records.get(a.id);
    };
    const inspectNames = phase => {
      for (const a of actors.values()) {
        if (a.lifecycle || a.member.status !== 'working' || a.id === hoveredId || a.id === selectedId || !a.name.textContent || a.label.style.display === 'none' || a.label.style.visibility === 'hidden') continue;
        if (a.name.textContent !== '繁忙中' && (phase !== 'sync' || beforeNames.get(a.id) === '繁忙中')) {
          report.labels[phase === 'sync' ? 'syncNameFlashes' : 'wrongNameSamples']++;
          anomaly('wrong-busy-name', a.id, { phase, text: a.name.textContent });
        }
      }
    };
    return {
      beforeSync() { beforeNames = new Map([...actors.values()].map(a => [a.id, a.name.textContent])); },
      sync() { report.syncs++; inspectNames('sync'); },
      sample(now) {
        report.frames++;
        const cameraNow = [...camera.matrixWorld.elements, ...camera.projectionMatrix.elements, width, height];
        const cameraStable = lastCamera && !difference(cameraNow, lastCamera, .00001); lastCamera = cameraNow;
        for (const a of actors.values()) {
          const r = actorRecord(a), position = xyz(a.group.position), target = xyz(a.target), scale = xyz(a.group.scale);
          const moving = !!(a.route?.length || a.delivery || a.coffee);
          const pose = [a.seated || 0, a.sleepBlend || 0, ...xyz(a.group.rotation)];
          const rect = a.label.getBoundingClientRect(), visible = a.label.style.display !== 'none' && a.label.style.visibility !== 'hidden' && rect.width > 0;
          const current = { position, target, scale, pose, width: rect.width, height: rect.height,
            left: parseFloat(a.label.style.left), top: parseFloat(a.label.style.top), visible };
          if (a.member.isRoot) {
            Object.assign(report.root, { position, target, slotKind: a.slotKind, route: (a.delivery?.route || a.route).map(xyz), id: a.id, room: a.room, status: a.member.status, isWatchingTV: !!a.isWatchingTV, isSleeping: !!a.isSleeping, isCalling: !!a.isCalling, delivery: a.delivery?.phase || null, carryingDocument: !!a.document.visible, insideBoss: insideCoordination(a.group.position) });
            if (a.isWatchingTV) { report.root.tvFrames++; if (!r.tv) report.root.tvVisits++; } r.tv = !!a.isWatchingTV;
          } else if (excluded.has(a.id)) {
            const item = report.participants[a.id] ||= { workingSeen: false, workingFrames: 0, sleepingSeen: false, sleepBeforeWorking: false };
            if (a.isSleeping && !item.workingSeen) item.sleepBeforeWorking = true;
            if (a.member.status === 'working') { item.workingSeen = true; item.workingFrames++; }
            if (a.isSleeping) item.sleepingSeen = true;
            Object.assign(item, { status: a.member.status, room: a.room, isSleeping: !!a.isSleeping, delivery: a.delivery?.phase || null, meeting: null, lifecycle: a.lifecycle || null });
          } else {
            const item = report.nonparticipants[a.id] ||= { armed: false, awakeFramesAfterSleep: 0, targetChanges: 0, scaleChanges: 0, positionChanges: 0 };
            if (!r.baseline) {
              if (a.isSleeping && !moving) { r.sleepAt ??= now; if (now - r.sleepAt >= 1000) { r.baseline = current; item.armed = true; } }
              else r.sleepAt = null;
            } else {
              if (!a.isSleeping) { item.awakeFramesAfterSleep++; if (r.previous?.sleeping !== false) anomaly('nonparticipant-awake', a.id); }
              for (const field of ['target', 'scale', 'position']) if (difference(current[field], r.baseline[field], .001) && (!r.previous || difference(current[field], r.previous[field], .001))) {
                item[field + 'Changes']++; anomaly('nonparticipant-' + field, a.id, { initial: r.baseline[field], actual: current[field] });
              }
            }
            Object.assign(item, { status: a.member.status, isSleeping: !!a.isSleeping });
          }
          if (a.delivery) report.deliveryFrames++;
          const flow = report.flow ||= { phoneFrames: 0, pickupFrames: 0, coffeeFrames: 0, deskSleepFrames: 0, rootOutsideCommandFrames: 0, pickupOutsideCommandFrames: 0, waitingFrames: 0, rootDirectHandoffFrames: 0, rootReturnFrames: 0, rootCarryingFrames: 0 };
          if (a.isCalling) flow.phoneFrames++;
          if (a.isWaiting) flow.waitingFrames++;
          if (a.member.isRoot && a.delivery?.phase === 'handoff') flow.rootDirectHandoffFrames++;
          if (a.member.isRoot && ['return', 'settling'].includes(a.delivery?.phase)) flow.rootReturnFrames++;
          if (a.member.isRoot && a.document.visible) flow.rootCarryingFrames++;
          if (a.isDrinkingCoffee) flow.coffeeFrames++;
          if (!a.member.isRoot && a.isSleeping && a.slotKind === 'desk') flow.deskSleepFrames++;
          if (a.member.isRoot && !insideCoordination(a.group.position)) flow.rootOutsideCommandFrames++;
          const item = report.participants[a.id];
          if (item) Object.assign(item, { slotKind: a.slotKind, target, position, isWaiting: !!a.isWaiting, physicalRoom: Object.keys(rooms).find(key => { const r = rooms[key]; return a.group.position.x > r.x-r.w/2 && a.group.position.x < r.x+r.w/2 && a.group.position.z > r.z-r.d/2 && a.group.position.z < r.z+r.d/2; }) || 'corridor', isCalling: !!a.isCalling, coffee: a.coffee?.phase || null, isDrinkingCoffee: !!a.isDrinkingCoffee });
          const stable = r.previous && cameraStable && !moving && !difference(position, r.previous.position, .0001) && !difference(scale, r.previous.scale) && !difference(pose, r.previous.pose, .0001);
          r.stableFrames = stable ? r.stableFrames + 1 : 0;
          if (r.stableFrames >= 5 && current.visible && r.previous.visible && a.member.status === 'working') {
            report.labels.stableSamples++;
            if (Math.abs(rect.width - r.previous.width) > .1 || Math.abs(rect.height - r.previous.height) > .1) { report.labels.sizeChanges++; anomaly('stable-label-size', a.id); }
            if (Math.abs(current.left - r.previous.left) > .7 || Math.abs(current.top - r.previous.top) > .7) { report.labels.anchorChanges++; anomaly('stable-label-anchor', a.id, { before: [r.previous.left, r.previous.top], after: [current.left, current.top] }); }
          }
          r.previous = { ...current, sleeping: !!a.isSleeping };
        }
        inspectNames('frame'); report.completedDeliveries = completedDeliveries;
        report.phoneCount = Number(stage.dataset.phoneCount || 0); report.pickupCount = Number(stage.dataset.pickupCount || 0); report.coffeeCount = Number(stage.dataset.coffeeCount || 0);
        report.reviewMeetingCount = 0;
        report.rootHandoffCount = Number(stage.dataset.rootHandoffCount || 0); report.rootReturnCount = Number(stage.dataset.rootReturnCount || 0); report.lastRootHandoff = stage.dataset.lastRootHandoff; report.lastRootReturn = stage.dataset.lastRootReturn;
        report.lastPhone = stage.dataset.lastPhone; report.lastPickup = stage.dataset.lastPickup; report.lastCoffee = stage.dataset.lastCoffee;
        report.lastDelivery = stage.dataset.lastDelivery; report.activeMeeting = null; report.recruitmentCount = Number(stage.dataset.recruitmentCount); report.departureCount = Number(stage.dataset.departureCount); report.arriving = [...actors.values()].filter(a => a.lifecycle === 'arriving').map(a => a.id); report.leaving = [...departingActors.keys()]; report.rooms = officePlan?.rooms.length || 0; report.deskHandoffCount = Number(stage.dataset.deskHandoffCount || 0);
        if (now - lastFlush >= 500) { report.updatedAt = new Date().toISOString(); stage.dataset.liveAudit = JSON.stringify(report); lastFlush = now; }
      }
    };
  })() : null;

  let renderCount = 0;
  const updateAnimationState = () => { stage.dataset.animationState = contextLost ? 'context-lost' : !active || document.hidden ? 'hidden' : paused ? 'paused' : reduced ? 'reduced-motion' : 'running'; };
  function renderOnce() {
    if (contextLost) return;
    controls.update(); updateEdges(); updateEmploymentDisplay();
    const transfer = document.getElementById('officeTransfer');
    const inTransit = [...actors.values()].filter(a => a.delivery && a.delivery.phase !== 'settling').length;
    const transferText = inTransit ? `${inTransit} 位成员正在工位间递送文件` : Number(stage.dataset.deskHandoffCount) > 0 ? `已完成 ${stage.dataset.deskHandoffCount} 次工位交接` : '文件直接送达收件人工位';
    if (transfer && transfer.textContent !== transferText) transfer.textContent = transferText;
    renderer.render(scene, camera); updateLabels(); needsFrame = false;
    stage.dataset.renderCount = String(++renderCount);
    if (liveAudit) liveAudit.sample(performance.now());
  }
  function frame(now) {
    raf = 0;
    active = officeIsVisible();
    if (!active || contextLost) { taskTooltip.hidden = true; updateAnimationState(); return; }
    raf = requestAnimationFrame(frame);
    if (now - lastFrame < 1000 / 30) return;
    if ((paused || reduced) && !needsFrame) { controls.update(); return; }
    const dt = Math.max(0, Math.min((now - lastTime) / 1000, .07)); lastTime = now; lastFrame = now;
    if (!paused) elapsed += dt;
    if (!paused) {
      for (const actor of [...actors.values(), ...departingActors.values()]) animateActor(actor, dt);
      advanceEmployment();
    }
    renderOnce();
  }
  function resume() {
    active = officeIsVisible();
    updateAnimationState();
    if (!raf && active && !contextLost && !document.hidden) { lastTime = performance.now(); raf = requestAnimationFrame(frame); }
  }
  function stop() { if (raf) cancelAnimationFrame(raf); raf = 0; taskTooltip.hidden = true; updateAnimationState(); }
  function resize() {
    const rect = stage.getBoundingClientRect(); if (!rect.width || !rect.height) return;
    width = rect.width; height = rect.height;
    renderer.setSize(width, height, false);
    const aspect = width / height;
    // Fit the actual rotated footprint, including narrow portrait panels.
    const view = camera.matrixWorld.elements, depth = grid.bottom - grid.currentTop + grid.edge * 2;
    const projectedW = Math.abs(view[0]) * floorWidth + Math.abs(view[2]) * depth;
    const projectedH = Math.abs(view[4]) * floorWidth + Math.abs(view[6]) * depth + Math.abs(view[5]) * 3.2;
    const halfHeight = Math.max(6.5, (projectedH + 2) / 2, (projectedW + 2) / (aspect * 2));
    camera.left = -halfHeight * aspect; camera.right = halfHeight * aspect; camera.top = halfHeight; camera.bottom = -halfHeight;
    camera.updateProjectionMatrix(); needsFrame = true; if (active && !contextLost) renderOnce();
  }
  function pick(event) {
    const rect = renderer.domElement.getBoundingClientRect();
    pointer.set((event.clientX - rect.left) / rect.width * 2 - 1, -(event.clientY - rect.top) / rect.height * 2 + 1);
    raycaster.setFromCamera(pointer, camera);
    return raycaster.intersectObjects(actorGroup.children, true).find(hit => hit.object.userData.memberId)?.object.userData.memberId || null;
  }
  let pointerDown = null;
  renderer.domElement.addEventListener('pointerdown', e => { pointerDown = { x: e.clientX, y: e.clientY }; });
  renderer.domElement.addEventListener('pointerup', e => {
    if (pointerDown && Math.hypot(e.clientX - pointerDown.x, e.clientY - pointerDown.y) < 6) { const id = pick(e); if (id) selectMember(id, false); else deselectMember(); }
    pointerDown = null;
  });
  renderer.domElement.addEventListener('pointermove', e => { hoveredId = pick(e); renderer.domElement.style.cursor = hoveredId ? 'pointer' : 'grab'; needsFrame = true; });
  renderer.domElement.addEventListener('pointerleave', () => { hoveredId = null; needsFrame = true; });
  renderer.domElement.addEventListener('webglcontextlost', e => { e.preventDefault(); contextLost = true; stage.dataset.webglState = 'lost'; stop(); say('3D 显示暂时中断，正在等待恢复；成员数据仍保留。'); });
  renderer.domElement.addEventListener('webglcontextrestored', () => { contextLost = false; stage.dataset.webglState = 'ready'; say(`${actors.size} 位真实成员 · 3D 显示已恢复`); resize(); resume(); });
  document.getElementById('officeReset')?.addEventListener('click', home);
  for (const [id, multiplier] of [['officeZoomIn', 1.2], ['officeZoomOut', 1 / 1.2]]) document.getElementById(id)?.addEventListener('click', () => { camera.zoom = THREE.MathUtils.clamp(camera.zoom * multiplier, .55, controls.maxZoom); camera.updateProjectionMatrix(); needsFrame = true; if (paused) renderOnce(); });
  document.getElementById('officePause')?.addEventListener('click', event => {
    paused = !paused; event.currentTarget.setAttribute('aria-pressed', String(paused)); event.currentTarget.textContent = paused ? '继续动态' : '暂停动态';
    updateAnimationState();
    say(paused ? '人物动态已暂停，仍可旋转、缩放和查看成员。' : `${actors.size} 位真实成员 · 动态已继续`); needsFrame = true;
  });
  document.getElementById('officeLinks')?.addEventListener('change', () => { needsFrame = true; if (paused) renderOnce(); });
  renderer.domElement.addEventListener('keydown', event => {
    if (event.key === 'Home' || event.key === '0') { event.preventDefault(); home(); }
    else if (event.key === '+' || event.key === '=') document.getElementById('officeZoomIn')?.click();
    else if (event.key === '-') document.getElementById('officeZoomOut')?.click();
    else if (event.key === 'Escape') deselectMember();
  });
  // Clicking anywhere outside the stage, name labels or detail card releases the selection.
  document.addEventListener('pointerdown', e => {
    if (selectedId == null) return;
    if (e.target.closest?.('#officeStage, .office-person-label, #officeDetail, #sideMembers, .office-controls, dialog')) return;
    deselectMember();
  });
  window.addEventListener('swarm-state', event => syncState(event.detail));
  window.addEventListener('swarm-focus', event => { if (event.detail?.id != null) selectMember(String(event.detail.id), true); });
  window.addEventListener('swarm-view', event => { active = !!event.detail?.active && officeIsVisible(); if (active) { resize(); resume(); } else stop(); });
  document.addEventListener('visibilitychange', () => { active = officeIsVisible(); if (active) { resize(); resume(); } else stop(); });
  const reduceChange = event => { reduced = event.matches; if (reduced) for (const actor of actors.values()) { actor.coffee = null; actor.coffeeRequest = null; actor.isDrinkingCoffee = false; actor.cup.visible = false; actor.group.position.copy(actor.target); actor.route = []; animateActor(actor, 0); } if (reduced) finishReducedEmployment(); updateAnimationState(); needsFrame = true; };
  media.addEventListener('change', reduceChange);
  const hideTooltip = () => { taskTooltip.hidden = true; needsFrame = true; };
  window.addEventListener('scroll', hideTooltip, true);
  const observer = new ResizeObserver(resize); observer.observe(stage);
  // Release GPU allocations if the hosting document is actually discarded.
  window.addEventListener('pagehide', event => {
    if (event.persisted) { stop(); return; }
    stop(); observer.disconnect(); controls.dispose(); media.removeEventListener('change', reduceChange);
    window.removeEventListener('scroll', hideTooltip, true); taskTooltip.remove();
    for (const actor of [...actors.values(), ...departingActors.values()]) disposeActor(actor);
    for (const line of edgeGroup.children) { line.geometry.dispose(); line.material.dispose(); }
    for (const texture of textTextures) texture.dispose();
    for (const material of layoutMaterials) material.dispose();
    staticGroup.traverse(o => { if (o.isSprite) o.material.dispose(); });
    for (const material of materials.values()) material.dispose();
    boxGeometry.dispose(); cylinderGeometry.dispose(); renderer.dispose();
  });
  window.addEventListener('pageshow', () => { active = officeIsVisible(); if (active) { resize(); resume(); } else stop(); });
  controls.addEventListener('change', () => { needsFrame = true; });
  syncState(window.swarmBoardState || { members: [], edges: [] }); resize(); resume();
}
