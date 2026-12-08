// EchoPi Schale v3 ohne Noppen — mm; generated from design/build.py and parameters.json
// Export of the exact CSG geometry. Change parameters.json and rebuild for parametric editing.
// Prototyp: Passform am Gerät noch nicht geprüft.
union() {
difference() {
translate([0, 0, 0]) {
cylinder(h=3.3, r1=46.45, r2=46.45, $fn=256);
}
translate([0, 0, -1]) {
cylinder(h=5, r1=42.45, r2=42.45, $fn=256);
}
}
rotate([0, 0, 30]) {
intersection() {
translate([40.25, -4, 3]) {
cube([7.2, 8, 2]);
}
translate([0, 0, 3]) {
cylinder(h=2, r1=46.45, r2=46.45, $fn=256);
}
}
}
rotate([0, 0, 150]) {
intersection() {
translate([40.25, -4, 3]) {
cube([7.2, 8, 2]);
}
translate([0, 0, 3]) {
cylinder(h=2, r1=46.45, r2=46.45, $fn=256);
}
}
}
rotate([0, 0, 270]) {
intersection() {
translate([40.25, -4, 3]) {
cube([7.2, 8, 2]);
}
translate([0, 0, 3]) {
cylinder(h=2, r1=46.45, r2=46.45, $fn=256);
}
}
}
}
