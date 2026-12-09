import * as THREE from 'three';
import { GLTFLoader } from './vendor/GLTFLoader.js';
import './bau.js';

const ruhig = matchMedia('(prefers-reduced-motion: reduce)').matches || location.search.includes('ruhig');
const canvas = document.getElementById('buehne');
const FARBE_UNTEN = new THREE.Color('#c77dff');
const FARBE_OBEN = new THREE.Color('#f08bff');
const HINTERGRUND = '#000000';

/* ---------- Szene ---------- */
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: 'low-power' });
} catch (e) { document.querySelectorAll('.rein').forEach(el => el.classList.add('zu')); throw e; }
renderer.setClearColor(0x000000, 1);
const scene = new THREE.Scene();
const FOV = 30, KAMERA_Z = 7;
const camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 50);
camera.position.set(0, 0, KAMERA_Z);

scene.add(new THREE.HemisphereLight(0xf0eaff, 0x2a1f4a, 1.4));
const key = new THREE.DirectionalLight(0xffffff, 2.2); key.position.set(-2.5, 3, 4); scene.add(key);
const rim = new THREE.DirectionalLight(0x9a6bff, 3.2); rim.position.set(3, 1.5, -3); scene.add(rim);

/* Gruppen: pos = Bildschirmplatz, pose = Drehung/Kippung, tier = Atmen/Schweben */
const pos = new THREE.Group(); scene.add(pos);
const pose = new THREE.Group(); pos.add(pose);

/* Glow hinter dem Maskottchen */
function weicherPunkt(rgb, staerke = 1) {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d'); const v = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (let k = 0; k <= 10; k++) { const r = k / 10; v.addColorStop(r, `rgba(${rgb},${(staerke * Math.pow(1 - r, 3)).toFixed(4)})`); }
  g.fillStyle = v; g.fillRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: weicherPunkt('170,130,255', .6), depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.3 }));
glow.scale.set(5.2, 5.2, 1); glow.position.z = -1.2; pos.add(glow);

/* Partikel */
const N = 110;
const pg = new THREE.BufferGeometry();
const pp = new Float32Array(N * 3), ps = new Float32Array(N);
for (let i = 0; i < N; i++) { pp[i*3] = (Math.random()-.5)*14; pp[i*3+1] = (Math.random()-.5)*9; pp[i*3+2] = -4 + Math.random()*5; ps[i] = .4 + Math.random()*.9; }
pg.setAttribute('position', new THREE.BufferAttribute(pp, 3));
const punkte = new THREE.Points(pg, new THREE.PointsMaterial({ size: 0.055, map: weicherPunkt('235,225,255', 1), color: 0xd8d0ff, transparent: true, opacity: 0.4, depthWrite: false, blending: THREE.AdditiveBlending, sizeAttenuation: true }));
scene.add(punkte);

/* ---------- Maskottchen: Material nur im Code ---------- */
const U = {
  uUnten: { value: FARBE_UNTEN }, uOben: { value: FARBE_OBEN },
  uPix: { value: 0.034 }, uBlink: { value: 1 }, uAugen: { value: new THREE.Vector2(0, 0) }, uGlimm: { value: 0.0 },
  // Auge links: Dreieck A,B,C in Objektkoordinaten (x,y); rechtes Auge wird an x=uMitte gespiegelt
  uA: { value: new THREE.Vector2(-0.43, -0.22) }, uB: { value: new THREE.Vector2(-0.06, -0.55) }, uC: { value: new THREE.Vector2(-0.43, -0.56) },
  uMitte: { value: 0.0 },
};
window.PIPIX_U = U;
let maskottchen = null, kopfhoehe = 1;

new GLTFLoader().load('assets/pipix.glb', gltf => {
  const mesh = gltf.scene.getObjectByProperty('isMesh', true);
  const mat = mesh.material;
  mat.side = THREE.DoubleSide; mat.metalness = 0; mat.roughness = 0.62; mat.normalScale.set(1.15, 1.15);
  mat.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, U);
    sh.vertexShader = 'varying vec3 vObj;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvObj = position;');
    sh.fragmentShader = `varying vec3 vObj;
uniform vec3 uUnten,uOben; uniform float uPix,uBlink,uGlimm,uMitte; uniform vec2 uA,uB,uC,uAugen;
float kante(vec2 p,vec2 a,vec2 b){ return (b.x-a.x)*(p.y-a.y)-(b.y-a.y)*(p.x-a.x); }
float dreieck(vec2 p,vec2 a,vec2 b,vec2 c){
  float d1=kante(p,a,b),d2=kante(p,b,c),d3=kante(p,c,a);
  bool neg=(d1<0.)||(d2<0.)||(d3<0.), pos=(d1>0.)||(d2>0.)||(d3>0.);
  return (neg&&pos)?0.:1.; }
float auge(vec2 p){ // p relativ zur Kopfmitte, linkes Auge; Pixelraster wie im Logo
  vec2 q=(floor(p/uPix)+.5)*uPix;
  float cy=(uA.y+uC.y)*.5; q.y=cy+(q.y-cy)/max(uBlink,.04);
  return dreieck(q,uA,uB,uC); }
float augeMitHalo(vec2 p,out float halo){
  vec2 m=vec2(-.2,-.45); vec2 m2=vec2(uMitte*2.-m.x,m.y);
  halo=exp(-dot(p-m,p-m)*9.)+exp(-dot(p-m2,p-m2)*9.);
  float l=auge(p), r=auge(vec2(2.*uMitte-p.x,p.y)); return max(l,r); }
` + sh.fragmentShader
      .replace('#include <color_fragment>', `#include <color_fragment>
{
  float g=clamp((vObj.y+.9)/1.8,0.,1.);
  vec3 farbe=mix(uUnten,uOben,smoothstep(.0,1.,g));
  farbe*=1.0+.06*sin(vObj.x*5.+vObj.z*3.);
  vec2 p=vObj.xy+uAugen;
  float halo; float aug=augeMitHalo(p,halo);
  float vorn=smoothstep(.15,.4,vObj.z);
  aug*=vorn; halo*=vorn;
  diffuseColor.rgb=mix(farbe,vec3(.012,.008,.02),aug);
  eyeGlow=halo*(1.-aug)*uGlimm;
}`)
      .replace('void main() {', 'float eyeGlow=0.;\nvoid main() {')
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
totalEmissiveRadiance+=vec3(.95,.45,1.)*eyeGlow;`);
  };
  mat.needsUpdate = true;

  // Geometrie mittig/auf Einheitsgroesse
  const box = new THREE.Box3().setFromObject(mesh);
  const c = box.getCenter(new THREE.Vector3());
  gltf.scene.position.sub(c);
  const groesse = box.getSize(new THREE.Vector3()).x;
  maskottchen = gltf.scene; maskottchen.userData.breite = groesse;
  pose.add(maskottchen);
  canvas.classList.add('da');
  anfrage();
}, undefined, e => console.warn('Modell konnte nicht geladen werden', e));

/* ---------- Layout: Platz je Abschnitt (Bildschirmanteile) ---------- */
const abschnitte = [...document.querySelectorAll('.abschnitt')];
let W = 1, H = 1, schmal = false, dpr = 1;
function groesse() {
  W = innerWidth; H = innerHeight; schmal = W <= 800;
  dpr = Math.min(devicePixelRatio || 1, schmal ? 1.75 : 2);
  renderer.setPixelRatio(dpr); renderer.setSize(W, H, false);
  camera.aspect = W / H; camera.updateProjectionMatrix();
  anfrage();
}
/* Slot: x,y in Bildschirmanteilen, d = Durchmesser als Anteil von min(W,H) bzw. Pixel */
function ende() { // Maskottchen haengt mittig ueber dem Terminalfenster, bewegt sich mit der Seite
  const k = document.getElementById('kopfplatz'); if (!k) return { x: .5, y: .3, d: 200 };
  const r = k.getBoundingClientRect();
  return { x: .5, y: (r.top + r.height * .5) / H, d: Math.min(r.height * .66, W * .5) };
}
function heroHandy() { // Handy: Ist die Sprechblase da, rutscht das Maskottchen darunter, damit es ganz zu sehen ist
  const d = Math.min(W * .44, H * .17), bl = document.getElementById('blase');
  if (bl && bl.classList.contains('da')) {
    const r = bl.getBoundingClientRect();
    return { x: .5, y: (r.bottom + 36 + d / 2) / H, d };
  }
  return { x: .5, y: .19, d };
}
function slot(i) {
  if (schmal) {
    const hero = Math.min(W * 0.66, H * 0.27);
    return [
      heroHandy(),
      { x: 1.0, y: .1, d: 2 },
      { x: 1.0, y: .1, d: 2 },
      { x: 1.0, y: .1, d: 2 },
      ende(),
    ][i];
  }
  const g = Math.min(W * .42, H * .76);
  return [
    { x: .72, y: .52, d: g },
    { x: .24, y: .5, d: g * .82 },
    { x: .76, y: .5, d: g * .7 },
    { x: .74, y: .52, d: g * 1.15 },
    ende(),
  ][i];
}
/* Posen: Drehung (y,x,z), Streckung (x,y) */
const POSEN = [
  { ry: -0.42, rx: 0.06, rz: 0.0, sx: 1, sy: 1 },        // Hero: schaut zum Text
  { ry: 0.55, rx: -0.12, rz: -0.07, sx: 1, sy: 1 },      // Faehigkeiten: dreht sich zur Liste
  { ry: -0.6, rx: -0.05, rz: 0.05, sx: 1, sy: 1 },       // Display: schaut aufs Display
  { ry: -0.5, rx: 0.2, rz: 0.1, sx: 1.06, sy: 0.9 },     // Wenig: duckt sich, leicht
  { ry: 0.0, rx: -0.05, rz: 0.0, sx: 1, sy: 1 },         // Ende: frontal
];

const sanft = t => t * t * (3 - 2 * t);
function scrollStand() {
  const s = scrollY + H * 0.5;
  let i = 0;
  for (let k = 0; k < abschnitte.length; k++) if (abschnitte[k].offsetTop <= s) i = k;
  const a = abschnitte[i], h = a.offsetHeight;
  const f = Math.min(1, Math.max(0, (s - a.offsetTop) / h));
  const naechste = Math.min(i + 1, abschnitte.length - 1);
  const t = i === naechste ? 0 : sanft(Math.min(1, Math.max(0, (f - 0.62) / 0.38)));
  return { i, naechste, t };
}

/* ---------- Zustand, Maus, Bewegung ---------- */
const ist = { x: 0, y: 0, s: 1, ry: 0, rx: 0, rz: 0, sx: 1, sy: 1, wirbel: 0 };
const maus = { x: 0, y: 0, zx: 0, zy: 0 }; // Ziel / geglaettet, -1..1 relativ zum Maskottchen
let scrollWirbel = 0, letzterScroll = scrollY, zeit0 = performance.now();
const bleib = { an: false };

addEventListener('pointermove', e => {
  if (ruhig) return;
  const sl = lage;
  maus.x = Math.max(-1.4, Math.min(1.4, (e.clientX - sl.px) / (W * 0.5)));
  maus.y = Math.max(-1.4, Math.min(1.4, (e.clientY - sl.py) / (H * 0.5)));
  anfrage();
}, { passive: true });
addEventListener('pointerleave', () => { maus.x = maus.y = 0; });
addEventListener('scroll', anfrage, { passive: true });
addEventListener('resize', groesse);
document.addEventListener('visibilitychange', () => { if (!document.hidden) anfrage(); });

let lage = { px: W / 2, py: H / 2 };
let naechsterBlink = 2.5, blinkStart = -1;

function bild(jetzt) {
  bleib.an = false;
  const t = (jetzt - zeit0) / 1000;
  const dt = Math.min(0.05, (bild.l ? (jetzt - bild.l) / 1000 : 0.016)); bild.l = jetzt;
  const k = ruhig ? 1 : 1 - Math.pow(0.0015, dt);          // Daempfung fuer Platz/Pose
  const km = ruhig ? 1 : 1 - Math.pow(0.0008, dt);         // Daempfung Maus

  const { i, naechste, t: u } = scrollStand();
  const a = slot(i), b = slot(naechste), pa = POSEN[i], pb = POSEN[naechste];
  const mix = (p, q) => p + (q - p) * u;
  const ziel = {
    x: mix(a.x, b.x), y: mix(a.y, b.y), d: mix(a.d, b.d),
    ry: mix(pa.ry, pb.ry), rx: mix(pa.rx, pb.rx), rz: mix(pa.rz, pb.rz), sx: mix(pa.sx, pb.sx), sy: mix(pa.sy, pb.sy),
  };
  // Beim Wechsel eine kleine Drehung dazu
  const dy = scrollY - letzterScroll; letzterScroll = scrollY;
  scrollWirbel += Math.max(-.5, Math.min(.5, dy * 0.004)); scrollWirbel *= Math.pow(0.12, dt);
  const wechsel = Math.sin(u * Math.PI);

  ist.x += (ziel.x - ist.x) * k; ist.y += (ziel.y - ist.y) * k; ist.s += (ziel.d - ist.s) * k;
  ist.ry += (ziel.ry - ist.ry) * k; ist.rx += (ziel.rx - ist.rx) * k; ist.rz += (ziel.rz - ist.rz) * k;
  ist.sx += (ziel.sx - ist.sx) * k; ist.sy += (ziel.sy - ist.sy) * k;
  ist.wirbel = ruhig ? 0 : wechsel * 0.9 * Math.sign(u - 0.5 || 1) + scrollWirbel;

  // Bildschirm -> Welt
  const hoeheWelt = 2 * KAMERA_Z * Math.tan(THREE.MathUtils.degToRad(FOV / 2));
  const pxJeEinheit = H / hoeheWelt;
  pos.position.set((ist.x - 0.5) * W / pxJeEinheit, -(ist.y - 0.5) * H / pxJeEinheit, 0);
  lage.px = ist.x * W; lage.py = ist.y * H;
  const breite = maskottchen ? maskottchen.userData.breite : 1.9;
  const sc = (ist.s / pxJeEinheit) / breite;

  // Atmen, Schweben, Schwanken
  const atem = ruhig ? 0 : Math.sin(t * 1.5) * 0.012;
  const schweb = ruhig ? 0 : Math.sin(t * 0.9) * 0.07 + Math.sin(t * 0.37) * 0.03;
  const schwank = ruhig ? 0 : Math.sin(t * 0.5) * 0.07;
  maus.zx += (maus.x - maus.zx) * km; maus.zy += (maus.y - maus.zy) * km;

  // Vor und nach dem Aufbau (deckende Buehne) weich ein- und ausblenden statt hart abgeschnitten zu werden
  const bau = document.getElementById('aufbau');
  let weich = 1;
  if (bau) {
    const r = bau.getBoundingClientRect();
    const halb = ist.s * 0.7, mitteY = ist.y * H, frei = 0.2 * H;
    // weg, sobald die Buehnenkante das Maskottchen beruehrt; voll sichtbar erst mit etwas Abstand zur Kante
    const f = r.top > 0 ? (r.top - (mitteY + halb)) / frei : ((mitteY - halb) - r.bottom) / frei;
    weich = sanft(Math.min(1, Math.max(0, f)));
  }
  pos.visible = weich > 0.003;
  pos.scale.setScalar(Math.max(sc * (0.25 + 0.75 * weich), 0.0001));
  pose.position.y = schweb;
  pose.rotation.set(ist.rx + maus.zy * 0.2, ist.ry + schwank + maus.zx * 0.32 + ist.wirbel, ist.rz - maus.zx * 0.04, 'YXZ');
  pose.scale.set(ist.sx * (1 + atem), ist.sy * (1 - atem * 1.4), ist.sx * (1 + atem));

  // Augen folgen dem Cursor (kleine Verschiebung im Pixelraster) und blinzeln
  U.uAugen.value.set(-maus.zx * 0.022, -maus.zy * -0.018);
  U.uGlimm.value = ruhig ? 0.35 : 0.3 + Math.sin(t * 1.6) * 0.08;
  if (!ruhig) {
    if (blinkStart < 0 && t > naechsterBlink) { blinkStart = t; naechsterBlink = t + 2.5 + Math.random() * 3.5; }
    if (blinkStart >= 0) { const p = (t - blinkStart) / 0.22; U.uBlink.value = p >= 1 ? 1 : Math.max(0.06, Math.abs(1 - p * 2)); if (p >= 1) blinkStart = -1; }
  }

  glow.position.y = schweb * .5;
  glow.material.opacity = weich * (Math.min(1, ist.s / (Math.min(W, H) * 0.3)) * 0.26 + (ruhig ? 0 : Math.sin(t * 1.1) * 0.06));
  glow.scale.setScalar(Math.max(3.2, sc * breite * 2.7));

  // Partikel
  if (!ruhig) {
    const arr = pg.attributes.position.array;
    for (let n = 0; n < N; n++) { arr[n*3+1] += ps[n] * dt * 0.12; if (arr[n*3+1] > 4.6) arr[n*3+1] = -4.6; arr[n*3] += Math.sin(t * .3 + n) * dt * 0.02; }
    pg.attributes.position.needsUpdate = true;
  }
  punkte.position.y = scrollY * 0.0007;

  renderer.render(scene, camera);

  // weiterlaufen, solange etwas in Bewegung ist (ruhig: nur bei Anlass)
  if (!ruhig) anfrage();
  else if (Math.abs(ziel.x - ist.x) + Math.abs(ziel.d - ist.s) > 0.5) anfrage();
}
function anfrage() { if (!bleib.an && !document.hidden) { bleib.an = true; requestAnimationFrame(bild); } }

/* Einblenden der Texte beim Scrollen */
document.querySelectorAll('.spalte > *, .liste li, .zahlen > div').forEach((el, n) => { el.classList.add('rein'); el.style.transitionDelay = ((n % 6) * 70) + 'ms'; });
const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('zu'); io.unobserve(e.target); } }), { threshold: 0.15 });
document.querySelectorAll('.rein').forEach(el => ruhig ? el.classList.add('zu') : io.observe(el));

/* ?at=N springt zum N-ten Abschnitt (fuer Vorschau-Bilder) */
const at = new URLSearchParams(location.search).get('at');
if (at !== null && abschnitte[at]) { document.documentElement.style.scrollBehavior = 'auto'; scrollTo(0, abschnitte[at].offsetTop); }
groesse();

/* ---------- Installieren-Satz kopieren ---------- */
const adresse = document.getElementById('adresse');
const url = new URL('install.md', location.href); url.search = ''; url.hash = '';
if (adresse) adresse.textContent = url.href;
const knopf = document.getElementById('kopieren');
knopf?.addEventListener('click', async () => {
  const text = document.getElementById('satz').textContent.trim();
  try { await navigator.clipboard.writeText(text); }
  catch { const r = document.createRange(); r.selectNodeContents(document.getElementById('satz')); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
  knopf.textContent = document.documentElement.lang === 'en' ? 'Copied' : 'Kopiert'; knopf.classList.add('ok');
  setTimeout(() => { knopf.textContent = document.documentElement.lang === 'en' ? 'Copy' : 'Kopieren'; knopf.classList.remove('ok'); }, 1800);
});

/* ---------- Terminal unten: zieht sich auf, dann spielt das Video ---------- */
const fenster = document.getElementById('fenster');
if (fenster) {
  if (ruhig) fenster.classList.add('offen');
  else new IntersectionObserver((es, o) => { if (es[0].isIntersecting) { o.disconnect(); fenster.classList.add('offen'); } }, { threshold: 0.6 }).observe(fenster.parentElement.querySelector('.lead') || fenster);
}

/* Display- und Terminal-Video: spielen nur im Bild, bei wenig Bewegung nur das Standbild */
(() => {
  const io2 = new IntersectionObserver(es => es.forEach(e => { const v = e.target; if (e.isIntersecting) { v.preload = 'auto'; v.play().catch(() => {}); } else v.pause(); }), { threshold: 0.4 });
  for (const id of ['dvideo', 'tvideo']) { const v = document.getElementById(id); if (v && !ruhig) io2.observe(v); }
})();

// Burger-Menue (Handy)
{
  const b = document.getElementById('burger'), nav = document.getElementById('menue');
  const zu = () => { document.body.classList.remove('menue-offen'); b.setAttribute('aria-expanded', 'false'); };
  b.addEventListener('click', () => { const an = document.body.classList.toggle('menue-offen'); b.setAttribute('aria-expanded', an); });
  nav.addEventListener('click', e => { if (e.target.closest('a')) zu(); });
  addEventListener('keydown', e => { if (e.key === 'Escape') zu(); });
  addEventListener('resize', () => { if (innerWidth > 800) zu(); });
}

// Sprechblase: Desktop poppt nach dem ersten Scroll auf, Handy sofort oben (verschwindet beim Scrollen)
{
  const bl = document.getElementById('blase'); let weg = false, gezeigt = false;
  const pruefe = () => {
    const mobil = innerWidth <= 800;
    let an;
    if (mobil) { an = !weg && scrollY < 40 && gezeigt; }
    else {
      // Desktop: weg, sobald der Text des naechsten Abschnitts in die Blase hineinfaehrt
      const t = document.querySelector('#faehigkeiten .klein');
      const frei = !t || t.getBoundingClientRect().top > bl.getBoundingClientRect().bottom + 12;
      an = !weg && scrollY > 50 && frei;
    }
    bl.classList.toggle('da', an);
  };
  bl.querySelector('.blase-x').addEventListener('click', () => { weg = true; pruefe(); });
  addEventListener('scroll', pruefe, { passive: true });
  setTimeout(() => { gezeigt = true; pruefe(); setTimeout(() => { if (innerWidth <= 800) { weg = true; pruefe(); } }, 9000); }, 900);
  pruefe();
}
