// EchoPi Schale v3 ohne Noppen — mm; generated from design/build.py and parameters.json
// Export of the exact CSG geometry. Change parameters.json and rebuild for parametric editing.
// Prototyp: Passform am Gerät noch nicht geprüft.
difference() {
union() {
union() {
difference() {
translate([0, 0, 0]) {
cylinder(h=6.3, r1=46.25, r2=46.25, $fn=256);
}
translate([0, 0, -1]) {
cylinder(h=8, r1=42.25, r2=42.25, $fn=256);
}
}
rotate([0, 0, 30]) {
intersection() {
translate([40.25, -4, 6]) {
cube([7, 8, 2]);
}
translate([0, 0, 6]) {
cylinder(h=2, r1=46.25, r2=46.25, $fn=256);
}
}
}
rotate([0, 0, 150]) {
intersection() {
translate([40.25, -4, 6]) {
cube([7, 8, 2]);
}
translate([0, 0, 6]) {
cylinder(h=2, r1=46.25, r2=46.25, $fn=256);
}
}
}
rotate([0, 0, 270]) {
intersection() {
translate([40.25, -4, 6]) {
cube([7, 8, 2]);
}
translate([0, 0, 6]) {
cylinder(h=2, r1=46.25, r2=46.25, $fn=256);
}
}
}
}
translate([0, -6, 29]) {
rotate([65, 0, 0]) {
union() {
difference() {
translate([-33.1, -5.1, 0]) {
hull() {
translate([2.5, 2.5, 0]) {
cylinder(h=4, r1=2.5, r2=2.5, $fn=32);
}
translate([2.5, 90.1, 0]) {
cylinder(h=4, r1=2.5, r2=2.5, $fn=32);
}
translate([63.7, 2.5, 0]) {
cylinder(h=4, r1=2.5, r2=2.5, $fn=32);
}
translate([63.7, 90.1, 0]) {
cylinder(h=4, r1=2.5, r2=2.5, $fn=32);
}
}
}
translate([-20.5, 12, -1]) {
hull() {
translate([3, 3, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
translate([3, 10, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
translate([38, 3, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
translate([38, 10, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
}
}
translate([-20.5, 34, -1]) {
hull() {
translate([3, 3, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
translate([3, 10, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
translate([38, 3, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
translate([38, 10, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
}
}
translate([-20.5, 56, -1]) {
hull() {
translate([3, 3, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
translate([3, 10, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
translate([38, 3, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
translate([38, 10, 0]) {
cylinder(h=6, r1=3, r2=3, $fn=32);
}
}
}
translate([-10.5, -6.1, -1]) {
cube([21, 10, 11]);
}
}
difference() {
translate([-33.1, -5.1, 3.8]) {
cube([66.2, 2.6, 5.2]);
}
translate([-10.5, -6.1, -1]) {
cube([21, 10, 11]);
}
}
difference() {
translate([-33.1, -5.1, 3.8]) {
cube([2.6, 92.6, 5.2]);
}
translate([-34.1, 7, 3.7]) {
cube([4.6, 61, 11]);
}
}
difference() {
translate([30.5, -5.1, 3.8]) {
cube([2.6, 92.6, 5.2]);
}
translate([29.5, 7, 3.7]) {
cube([4.6, 61, 11]);
}
}
translate([-33.1, 0.5, 7.2]) {
cube([5.9, 4.5, 1.8]);
}
translate([27.2, 0.5, 7.2]) {
cube([5.9, 4.5, 1.8]);
}
}
}
}
hull() {
translate([-47.75, -6, 0]) {
hull() {
translate([2, 2, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([2, 10, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([5, 2, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([5, 10, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
}
}
translate([0, -6, 29]) {
rotate([65, 0, 0]) {
translate([-32, -1, -1]) {
cube([5, 9, 4]);
}
}
}
}
hull() {
translate([-47.75, -6, 0]) {
hull() {
translate([2, 2, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([2, 10, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([5, 2, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([5, 10, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
}
}
translate([0, -6, 29]) {
rotate([65, 0, 0]) {
translate([-32, 40, -1]) {
cube([5, 9, 4]);
}
}
}
}
hull() {
translate([40.75, -6, 0]) {
hull() {
translate([2, 2, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([2, 10, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([5, 2, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([5, 10, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
}
}
translate([0, -6, 29]) {
rotate([65, 0, 0]) {
translate([27, -1, -1]) {
cube([5, 9, 4]);
}
}
}
}
hull() {
translate([40.75, -6, 0]) {
hull() {
translate([2, 2, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([2, 10, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([5, 2, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
translate([5, 10, 0]) {
cylinder(h=9, r1=2, r2=2, $fn=32);
}
}
}
translate([0, -6, 29]) {
rotate([65, 0, 0]) {
translate([27, 40, -1]) {
cube([5, 9, 4]);
}
}
}
}
}
translate([0, 0, -1]) {
cylinder(h=7.001, r1=42.25, r2=42.25, $fn=256);
}
}
