# Pass mark: communications for rescue teams (written 2026-12-07, before any code)

Two questions answered from terrain alone: can a point see a satellite fixed over the equator, and where would a drone have
to hover to give line of sight between two points.

**Rules fixed now.** Antennas 2 m above ground. Satellite must clear the terrain by 5 degrees. Radio rays use a 4/3 Earth
radius. An answer is YES only if both terrain models say yes, NO only if both say no, otherwise DOUBTFUL.

* **K1, exact answers.** On made-up terrain (flat ground, one wall, a point under the satellite) the code gives the answers
  worked by hand, to within 1 m or 0.1 degree.
* **K2, satellite, does the terrain data decide the same way twice?** On 2,000 random points per valley (satellite at
  83 E), the two terrain models agree in at least 95%.
* **K3, relay, does a hover point found on one terrain model hold on the other?** On 100 random pairs per valley that have
  no direct line of sight and for which a hover point of 120 m or less exists on the first model, the same position and
  height gives both links on the second model in at least 80%.

**If K1 fails nothing ships. If K2 fails the satellite answer is not shown; if K3 fails the relay answer is not shown.**
No second set of rules is tried.

What a pass would not show: that any radio or terminal works there. Antenna pattern, power, frequency, the clearance a
signal needs around the straight line (Fresnel zone), trees, buildings, weather and the drone's own ceiling are not in it.
No field measurement has been made.
