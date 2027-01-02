<!-- SPDX-License-Identifier: MIT -->
# qt6-declarative (Omamobile build)

Arch Linux's `qt6-declarative` `6.12.1-1` package rebuilt for `aarch64` with
two ABI-safe patches improving touchscreen scrolling physics and preventing
stale tap-storm replays after main-thread stalls.

| File | What it is |
| --- | --- |
| `PKGBUILD` | Arch's `qt6-declarative` `6.12.1-1` recipe adapted for `aarch64` (`pkgrel=1.1`, exact `qt6-base=$pkgver` pin) |
| `0001-flickable-natural-touch-scrolling-physics.patch` | Touch scrolling physics in `src/quick/items/qquickflickable.cpp` |
| `0002-delivery-drop-stale-touch-events.patch` | Stale press event guard in `src/quick/util/qquickdeliveryagent.cpp` |
| `test/all` | Packaging checks and standalone C++17 physics and stale-input unit tests |

## Patches

### `0001-flickable-natural-touch-scrolling-physics.patch`

Targets `src/quick/items/qquickflickable.cpp` only:

- **Uncapped touch velocity:** removes Qt's default 2500 px/s platform theme
  ceiling for touch drags and flicks when QML has not explicitly called
  `setMaximumFlickVelocity()`.
- **Two-phase touch deceleration (latched across `ListView::correctFlick`):**
  replaces constant linear deceleration on touch flicks with a short
  high-inertia cruise phase (up to 0.40 s) followed by velocity-proportional
  viscous braking (`dv/dt = -k_2 * v - a_0`) mapped onto a
  `QEasingCurve::BezierSpline` (always emitting the final `(1.0, 1.0)` knot)
  unless QML explicitly overrides `flickDeceleration`. `inTouchFlick` stays
  latched until `movementEnding()` or a new drag/wheel/programmatic `flick()`,
  so variable-height `ListView` `correctFlick` recalculations never drop back
  to the stock 2500 px/s ceiling mid-flick.
- **Chained multi-flick acceleration with catch-and-hold decay:** accumulates
  momentum across repeated same-direction touch flicks within a 700 ms window
  regardless of the `contentSize / viewSize > 10` threshold, while smoothly
  decaying and clearing pre-press carryover over hold duration (cleared at
  `>= 150 ms`) so catching and holding a spinning list never re-launches with
  stale velocity.
- **Finger-lift stillness deadzone:** tracks recent touch samples per active
  touch point ID over an 80 ms window; if the finger paused or moved less than
  6 px, lift velocity is zeroed. Slow careful positioning pullbacks (`>= 2 px`)
  zero velocity, while small final-frame capacitive lift roll-off on fast
  flicks is ignored unless the pullback is substantial (`>= 12 px` and
  `>= 15%` of forward travel).
- **Hyperbolic rubber-band overscroll and critically-damped spring return:**
  replaces linear `/ 2` touch overscroll drag with a smooth hyperbolic curve
  asymptotically capped at 30% of viewport extent, delegates out-of-bounds
  `DragOverBounds` releases (without `OvershootBounds`) directly to `fixup()`,
  and settles default bounds rebound with a critically-damped spring
  (`omega = 18 rad/s`).
- **Preserved behavior:** programmatic `flick()` / `flickTo()`, mouse drags,
  wheel scrolling, custom QML `rebound` transitions, and explicit QML
  `maximumFlickVelocity` / `flickDeceleration` overrides remain intact.

### `0002-delivery-drop-stale-touch-events.patch`

Targets `src/quick/util/qquickdeliveryagent.cpp` only:

- **32-bit wrap-safe clock-skew baseline with device cleanup:** tracks the
  minimum observed `(QElapsedTimer::msecsSinceReference() - event->timestamp())
  mod 2^32` per `QInputDevice` using signed 32-bit modular arithmetic,
  remaining accurate across `uint32_t` Wayland timestamp wrap-around and
  removing per-device entries via `QObject::destroyed` so hotplugged devices
  never leak or hit pointer-reuse ABA.
- **Stale press drop (> 500 ms) with zero stuck grabs:** drops stale
  `TouchBegin` and `MouseButtonPress` events arriving more than 500 ms late
  after a main-thread stall, along with their paired follow-up updates,
  double-clicks, moves, and releases. Mid-sequence multi-touch `TouchUpdate`
  presses are never marked dropped while existing fingers are delivered, and
  `MouseButtonDblClick` is only dropped when its paired `MouseButtonPress`
  was already dropped—guaranteeing every delivered press receives its release.
- **Safety guards:** events with `timestamp() == 0` (synthetic/test events)
  and keyboard events are never dropped; clock-domain jumps exceeding 15 s
  rebase the baseline so suspend/resume cannot stall input.

## ABI-safety invariant

Neither patch modifies any public or private Qt header (`qquickflickable_p.h`,
`qquickflickable_p_p.h`, `qquickdeliveryagent_p.h`, or
`qquickdeliveryagent_p_p.h`). Every class size, member offset, and vtable
matches upstream Qt `6.12.1` identically.

Per-instance auxiliary state lives in file-static, mutex-guarded
`QHash<const void *, ...>` registries (`Q_GLOBAL_STATIC`) keyed by private
object address and removed deterministically in
`QQuickFlickable::~QQuickFlickable()` and
`QQuickDeliveryAgentPrivate::~QQuickDeliveryAgentPrivate()`.

## Version pinning (`qt6-base=$pkgver`)

Qt Quick links against `Qt6::CorePrivate` and `Qt6::GuiPrivate`, whose
private ABI changes on every Qt minor and patch release. `PKGBUILD` pins
`depends=(... "qt6-base=$pkgver")` so `pacman` refuses to mix this build
with a mismatched `qt6-base` upgrade. Rebase `pkgver` whenever Arch Linux
ARM advances `qt6-base`.
