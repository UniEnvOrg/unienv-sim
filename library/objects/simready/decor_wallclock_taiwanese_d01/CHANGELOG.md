# Changelog

## 0.1.2

Use the held-joint rule for all three hands. Exclude contact between the hour
and minute hands: the real hands turn at different depths, but their convex
hulls intersect at home. Both also overlap the dial and already have body
contact exclusions. Keep those filters, all hand colliders, masses and visuals.
