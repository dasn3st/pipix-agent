import * as THREE from 'three';
import { GLTFLoader } from './vendor/GLTFLoader.js';

const ruhig = matchMedia('(prefers-reduced-motion: reduce)').matches || location.search.includes('ruhig');
const sec = document.getElementById('aufbau');
const canvas = document.getElementById('bau-canvas');
if (sec && canvas) {
  const schritte = [...sec.querySelectorAll('.schritte li')];
  const zaehler = document.getElementById('zaehler');
  const sm = t => { t = Math.min(1, Math.max(0, t)); return t * t * (3 - 2 * t); };

  let renderer, scene, cam, rig, teile = null, sichtbar = false, laedt = false, bereit = false;
  const mauss = { x: 0, y: 0, zx: 0, zy: 0 };
  const zustand = { mitte: 40, hoehe: 140, gier: 0.5 };

  function start() {
    if (laedt) return; laedt = true;
    try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'low-power' }); }
    catch (e) { return; }
    renderer.setClearColor(0x000000, 0);
    scene = new THREE.Scene();
    cam = new THREE.PerspectiveCamera(28, 1, 5, 3000);
    scene.add(new THREE.HemisphereLight(0xf0eaff, 0x3a2f5a, 3.4));
    const key = new THREE.DirectionalLight(0xffffff, 4.2); key.position.set(-200, 300, 400); scene.add(key);
    const fill = new THREE.DirectionalLight(0xffffff, 1.6); fill.position.set(150, 40, 500); scene.add(fill);
    const rim = new THREE.DirectionalLight(0x9a6bff, 5.0); rim.position.set(300, 150, -250); scene.add(rim);

    new GLTFLoader().load('assets/echopi.glb', gltf => {
      const m = []; gltf.scene.traverse(o => { if (o.isMesh) m.push(o); });
      const [schale, dot, pi, usb, display, glas] = m;
      // Blueprint: schwarze Flaeche (verdeckt Linien dahinter) + helle Kantenlinien, die sich "aufzeichnen"
      const kanten = (mesh, farbe, winkel) => {
        const fuell = new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
        mesh.material = fuell;
        const geo = new THREE.EdgesGeometry(mesh.geometry, winkel);
        const lm = new THREE.LineBasicMaterial({ color: farbe, transparent: true });
        for (const [dx, dy, dz] of [[0, 0, 0], [0.45, 0, 0], [0, 0.45, 0], [0, 0, 0.45]]) { const ls = new THREE.LineSegments(geo, lm); ls.position.set(dx, dy, dz); mesh.add(ls); }
        return { fuell, lm, geo, n: geo.attributes.position.count };
      };
      const eintraege = {
        schale: kanten(schale, 0xd9c2ff, 28), dot: kanten(dot, 0xb8c8ff, 6), pi: kanten(pi, 0x7df0c0, 28),
        usb: kanten(usb, 0xdfe6ff, 28), display: kanten(display, 0x8fe3ff, 28), glas: kanten(glas, 0xdff6ff, 28),
      };
      rig = new THREE.Group(); rig.rotation.x = -Math.PI / 2; scene.add(rig);
      const raster = new THREE.GridHelper(360, 18, 0x6a54b0, 0x33285a); raster.rotation.x = Math.PI / 2; raster.position.z = -26;
      raster.material.transparent = true; raster.material.opacity = 0.7; rig.add(raster);
      const einheit = (liste, namen, ab, ein, aus, anf, ende) => {
        const g = new THREE.Group(); liste.forEach(x => g.add(x)); rig.add(g);
        return { g, e: namen.map(n => eintraege[n]), hoch: ab, an: anf, ende, explode: ein };
      };
      // explode = Abstand nach oben (mm) im zerlegten Zustand; hoch = Oberkante im Zusammenbau
      teile = [
        einheit([dot], ['dot'], 6, 0, 0, -1, 0),
        einheit([pi, usb], ['pi', 'usb'], 116, 105, 0, 0.55, 0.95),
        einheit([display, glas], ['display', 'glas'], 121, 165, 0, 0.85, 1.25),
        einheit([schale], ['schale'], 112, 50, 0, 1.5, 1.9),
      ];
      bereit = true; zeichne();
    }, undefined, e => console.warn('Aufbau-Modell nicht geladen', e));
  }

  function groesse() {
    if (!renderer) return;
    const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return;
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, w < 800 ? 1.75 : 2));
    renderer.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix();
  }

  function fortschritt() {
    const r = sec.getBoundingClientRect(), total = r.height - innerHeight;
    return Math.min(1, Math.max(0, -r.top / total));
  }

  const augen = sec.querySelector('#augen');
  const etiketten = [...sec.querySelectorAll('.tag')];
  let letzterSchritt = -1, t0 = performance.now(), l = 0, an = false;
  function zeichne(jetzt = performance.now()) {
    an = false; if (!bereit || !sichtbar) return;
    const dt = Math.min(0.05, l ? (jetzt - l) / 1000 : 0.016); l = jetzt;
    const t = (jetzt - t0) / 1000, k = ruhig ? 1 : 1 - Math.pow(0.002, dt);
    groesse();
    const fest = new URLSearchParams(location.search).get('u');
    const p = fortschritt(), u = fest !== null ? +fest : Math.min(3.4, p * 3.9);
    const zu = sm((u - 2.45) / 0.85);                 // zusammenbauen
    let oben = 6, unten = -26;
    for (const T of teile) {
      const a = sm((u - T.an) / (T.ende - T.an || 1));
      const sichtbarT = T.an < 0 ? 1 : a;
      T.e.forEach(x => { x.fuell.opacity = sichtbarT; x.lm.opacity = 0.35 + 0.65 * sichtbarT; x.fuell.visible = x.lm.visible = sichtbarT > 0.01; x.geo.setDrawRange(0, Math.ceil(x.n * Math.min(1, sichtbarT * 1.15))); });
      // beim Erscheinen von oben einschweben
      const abstand = T.explode * (1 - zu) + (1 - sichtbarT) * 60;
      T.g.position.z = abstand;
      if (sichtbarT > 0.05) oben = Math.max(oben, T.hoch + T.explode * (1 - zu));
    }
    const mitte = (oben + unten) / 2, hoehe = Math.max(150, (oben - unten) * (canvas.clientWidth > 800 ? 1.3 : 1.55));
    zustand.mitte += (mitte - zustand.mitte) * k; zustand.hoehe += (hoehe - zustand.hoehe) * k;
    const aspect = cam.aspect, fov = THREE.MathUtils.degToRad(cam.fov);
    const breit = canvas.clientWidth > 800;
    // Modell sitzt rechts im Bild (Desktop) bzw. oben (Handy)
    const dist = Math.max(zustand.hoehe / 2 / Math.tan(fov / 2), (breit ? 150 : 190) / aspect);
    mauss.zx += (mauss.x - mauss.zx) * k; mauss.zy += (mauss.y - mauss.zy) * k;
    const gier = 0.55 + p * Math.PI * 2 + (ruhig ? 0 : Math.sin(t * 0.35) * 0.18) + mauss.zx * 0.35;
    rig.rotation.z = gier; // um die Hochachse (Modell-Z)
    rig.rotation.x = -Math.PI / 2 + mauss.zy * 0.08;
    const seite = breit ? dist * Math.tan(fov / 2) * aspect * 0.5 : 0;
    cam.position.set(0, zustand.mitte + dist * 0.12, dist);
    cam.lookAt(-seite, zustand.mitte + (breit ? 0 : zustand.hoehe * 0.06), 0);
    renderer.render(scene, cam);
    // Beschriftungen an den Teilen: Hoehe folgt dem Teil, nur im zerlegten Zustand sichtbar
    if (etiketten.length) {
      const h = canvas.clientHeight, off = canvas.offsetTop;
      [[0, 3], [1, 60], [2, 70]].forEach(([i, z0], n) => {
        const T = teile[i]; if (!T) return;
        const v = new THREE.Vector3(0, 0, z0); T.g.localToWorld(v); v.project(cam);
        const zf = innerWidth > 800 ? 0.8 : 1; // .tags ist per CSS-zoom verkleinert
        const y = (off + (1 - v.y) * 0.5 * h) / zf;
        const sichtbarT = i === 0 ? 1 : sm((u - T.an) / (T.ende - T.an || 1));
        const zeigen = sichtbarT > 0.92 && zu < 0.12;
        const el = etiketten[n]; el.style.transform = `translateY(${y.toFixed(1)}px) translateY(-50%)`; el.classList.toggle('an', zeigen);
      });
    }

    const s = u < 0.55 ? 0 : u < 1.45 ? 1 : u < 2.35 ? 2 : 3;
    if (s !== letzterSchritt) { letzterSchritt = s; schritte.forEach((li, i) => li.classList.toggle('an', i === s)); sec.querySelector('.bau-stage').classList.toggle('zeig', s === 3); if (s === 3 && augen && !ruhig) { augen.classList.remove('blitz'); void augen.getBoundingClientRect(); augen.classList.add('blitz'); } if (zaehler) zaehler.textContent = `0${s + 1} / 04`; }
    if (!ruhig) frage();
  }
  function frage() { if (!an && sichtbar && !document.hidden) { an = true; requestAnimationFrame(zeichne); } }

  addEventListener('pointermove', e => { if (ruhig) return; mauss.x = (e.clientX / innerWidth - 0.5) * 2; mauss.y = (e.clientY / innerHeight - 0.5) * 2; frage(); }, { passive: true });
  addEventListener('scroll', frage, { passive: true });
  addEventListener('resize', frage);
  new IntersectionObserver(es => { sichtbar = es[0].isIntersecting; if (sichtbar) { start(); frage(); if (bereit) zeichne(); } }, { rootMargin: '300px 0px' }).observe(sec);
  new IntersectionObserver(es => { if (es[0].isIntersecting) start(); }, { rootMargin: '1200px 0px' }).observe(sec);
}
