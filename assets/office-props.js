// Voxel furniture and room dressing. Everything is built from the helpers passed in,
// so the module owns no scene state of its own.
export function createProps({ THREE, box, glow, cylinder, mat, mix, boxGeometry, staticGroup, textTextures, layoutMaterials }) {
  function tiled(mesh, w, d, a, b) {
    const c = document.createElement('canvas'); c.width = c.height = 16; const x = c.getContext('2d');
    x.fillStyle = '#' + a.getHexString(); x.fillRect(0, 0, 16, 16); x.fillStyle = '#' + b.getHexString(); x.fillRect(0, 0, 8, 8); x.fillRect(8, 8, 8, 8);
    x.fillStyle = '#00000030'; x.fillRect(0, 0, 16, 1); x.fillRect(0, 0, 1, 16);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.magFilter = THREE.NearestFilter; t.minFilter = THREE.NearestFilter;
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(Math.max(1, Math.round(w / 1.2)), Math.max(1, Math.round(d / 1.2)));
    textTextures.push(t); const m = new THREE.MeshStandardMaterial({ map: t, roughness: .7 }); layoutMaterials.push(m); mesh.material = m; return mesh;
  }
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
    do { c.font = `${fs}px "Microsoft YaHei", "PingFang SC", system-ui, sans-serif`; fs -= 4; } while (c.measureText(label).width > 1100 && fs > 40);
    c.shadowColor = '#' + new THREE.Color(color).getHexString(); c.shadowBlur = 18; c.fillStyle = '#f2fffa'; c.fillText(label, 610, 94);
    const texture = new THREE.CanvasTexture(canvas); texture.colorSpace = THREE.SRGBColorSpace; texture.anisotropy = 4; texture.minFilter = THREE.LinearFilter; textTextures.push(texture);
    const faceMaterial = new THREE.MeshBasicMaterial({ map: texture }); layoutMaterials.push(faceMaterial);
    const face = new THREE.Mesh(boxGeometry, faceMaterial); face.position.set(0, 1.75, .102); face.scale.set(6.1, .9, .025); g.add(face);
    return g;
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
  return { tiled, sign, plant, roomDetails, desk, officeChair, executiveDesk };
}
