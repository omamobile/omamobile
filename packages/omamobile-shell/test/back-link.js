// SPDX-License-Identifier: MIT
// Node tests for plugins/omamobile.back/BackLink.js, the list Back asks
// before it sends Escape: the on-screen keyboard first, then the topmost
// registered shell surface, then (back() === "") Escape. Run by test/all.
// The file is a QML `.pragma library`; that line is dropped to load it here.
"use strict"
const assert = require("assert")
const fs = require("fs")
const path = require("path")
const vm = require("vm")

const file = path.join(__dirname, "../plugins/omamobile.back/BackLink.js")
const source = fs.readFileSync(file, "utf8")
assert.ok(/^\.pragma library$/m.test(source), "one instance per engine")
function load() {
  const box = {}
  vm.createContext(box)
  vm.runInContext(source.replace(/^\.pragma library$/m, ""), box, { filename: file })
  return box
}

const tests = []
const test = (name, fn) => tests.push([name, fn])

// A surface: registers under `name`, counts its Backs, and closes (takes
// itself off the list) when it gets one, as a real sheet does.
function surface(L, name, tier, log) {
  const s = { name, backs: 0, open: false }
  s.show = () => { s.open = true; L.register(s, () => { s.backs++; log.push(name); s.hide() }, tier, name) }
  s.hide = () => { s.open = false; L.unregister(s) }
  return s
}

test("nothing registered: Back is Escape", () => {
  const L = load()
  assert.strictEqual(L.back(), "")
  assert.deepStrictEqual(Array.from(L.names()), [])
})

test("the topmost surface closes, one per Back, and then Escape", () => {
  const L = load(), log = []
  const a = surface(L, "permission sheet", "surface", log), b = surface(L, "voice settings", "surface", log)
  a.show(); b.show()
  assert.deepStrictEqual(Array.from(L.names()), ["voice settings", "permission sheet"], "opened last, asked first")
  assert.strictEqual(L.back(), "voice settings")
  assert.deepStrictEqual(log, ["voice settings"], "one Back, one surface")
  assert.strictEqual(L.back(), "permission sheet")
  assert.strictEqual(L.back(), "", "both closed: the app gets Escape")
  assert.deepStrictEqual([a.backs, b.backs], [1, 1])
})

test("a surface that closed never swallows a later Back", () => {
  const L = load(), log = []
  const a = surface(L, "fingerprint setup", "surface", log)
  a.show(); a.hide()
  assert.strictEqual(L.back(), "")
  assert.strictEqual(a.backs, 0)
  // Open, closed by its own button, open again and closed by Back: still one each time.
  a.show(); a.hide(); a.show()
  assert.strictEqual(L.back(), "fingerprint setup")
  assert.strictEqual(L.back(), "")
  assert.strictEqual(a.backs, 1)
  assert.strictEqual(L.unregister(a), false, "already off the list")
})

test("the keyboard goes first, whatever opened when", () => {
  const L = load(), log = []
  const keys = surface(L, "keyboard", "keyboard", log), sheet = surface(L, "permission sheet", "surface", log)
  keys.show(); sheet.show()
  assert.deepStrictEqual(Array.from(L.names()), ["keyboard", "permission sheet"])
  assert.strictEqual(L.back(), "keyboard")
  assert.strictEqual(sheet.backs, 0, "the keyboard's Back closes nothing else")
  assert.strictEqual(L.back(), "permission sheet", "the next Back does what it would have done")
  assert.strictEqual(L.back(), "")
  // The keyboard coming up over an open sheet is still first.
  sheet.show(); keys.show()
  assert.strictEqual(L.back(), "keyboard")
  assert.strictEqual(L.back(), "permission sheet")
})

test("the keyboard up over an app: hidden, and nothing is sent", () => {
  const L = load(), log = []
  const keys = surface(L, "keyboard", "keyboard", log)
  keys.show()
  assert.strictEqual(L.back(), "keyboard", "no Escape this time")
  assert.strictEqual(L.back(), "", "then Escape, for the app")
})

test("the language sheet sits on the keyboard and goes before it", () => {
  const L = load(), log = []
  const keys = surface(L, "keyboard", "keyboard", log), lang = surface(L, "keyboard languages", "on-keyboard", log)
  lang.show(); keys.show()
  assert.strictEqual(L.back(), "keyboard languages")
  assert.strictEqual(L.back(), "keyboard")
  assert.strictEqual(L.back(), "")
})

test("registering again keeps the place and takes the new handler", () => {
  const L = load()
  const a = {}, b = {}
  let hit = ""
  L.register(a, () => { hit = "old" }, "surface", "a")
  L.register(b, () => { hit = "b" }, "surface", "b")
  L.register(a, () => { hit = "new" }, "surface", "a")
  assert.deepStrictEqual(Array.from(L.names()), ["b", "a"], "a did not jump over b")
  L.unregister(b)
  L.back()
  assert.strictEqual(hit, "new")
})

test("a handler that says false, or throws, passes the Back on", () => {
  const L = load()
  const a = {}, b = {}, c = {}
  let reached = 0
  L.register(a, () => { reached++ }, "surface", "a")
  L.register(b, () => false, "surface", "b")
  L.register(c, () => { throw new Error("broken") }, "surface", "c")
  assert.strictEqual(L.back(), "a")
  assert.strictEqual(reached, 1)
  L.unregister(a)
  assert.strictEqual(L.back(), "", "nobody used it: Escape")
})

test("a handler that closes another surface too: that one isn't asked", () => {
  const L = load()
  const a = {}, b = {}
  let asked = 0
  L.register(a, () => { asked++ }, "surface", "a")
  L.register(b, () => { L.unregister(a); return false }, "surface", "b")
  assert.strictEqual(L.back(), "")
  assert.strictEqual(asked, 0)
})

test("no owner or no handler is refused; an unknown tier is a surface", () => {
  const L = load()
  assert.strictEqual(L.register(null, () => {}, "surface", "x"), false)
  assert.strictEqual(L.register({}, "close", "surface", "x"), false)
  const keys = {}, odd = {}
  L.register(odd, () => {}, "sideways", "odd")
  L.register(keys, () => {}, "keyboard", "keyboard")
  assert.deepStrictEqual(Array.from(L.names()), ["keyboard", "odd"])
  L.clear()
  assert.deepStrictEqual(Array.from(L.names()), [])
})

test("the Overlay layer goes before the rest, whatever opened when", () => {
  const L = load(), log = []
  const sheet = surface(L, "permission sheet", "overlay", log), update = surface(L, "update", "surface", log)
  sheet.show(); update.show()
  assert.strictEqual(L.back(), "permission sheet", "the update sheet opened itself under it")
  assert.strictEqual(L.back(), "update")
})

test("a surface that isn't ours takes Back from the page under it", () => {
  const L = load()
  const page = {}, sheet = {}
  let hits = 0
  L.register(page, () => { hits++ }, "surface", "update", undefined, true)
  for (const ns of ["omarchy-polkit", "omarchy-menu", "omarchy-keyboard-panel"]) {
    L.layerEvent("openlayer", ns)
    assert.strictEqual(L.back(), "", ns + " gets the Escape")
    L.layerEvent("closelayer", ns)
  }
  assert.strictEqual(hits, 0)
  for (const ns of ["osk", "omarchy-notifications", "omarchy-osd", "omarchy-bar", "omamobile-wifi", ""]) L.layerEvent("openlayer", ns)
  L.layerEvent("closelayer", "omarchy-clipboard")
  L.layerEvent("workspacev2", "omarchy-menu")
  assert.strictEqual(L.back(), "update", "nothing of others is open")
  // A surface that never has the keyboard is asked as before.
  L.layerEvent("openlayer", "omarchy-menu")
  L.register(sheet, () => {}, "surface", "voice settings")
  assert.strictEqual(L.back(), "voice settings")
})

// A page: closes on the home swipe unless it is told to hold.
function page(L, name, tier, log) {
  const p = { hold: false }
  p.show = () => L.register(p, () => { log.push("back " + name) }, tier, name, () => {
    if (p.hold) return false
    log.push(name); L.unregister(p)
  }, true)
  return p
}

test("the home swipe closes every page, the topmost first, and no other surface", () => {
  const L = load(), log = []
  assert.strictEqual(L.home(), "")
  L.register({}, () => { log.push("home screen") }, "surface", "home screen")
  L.register({}, () => { log.push("keyboard") }, "keyboard", "keyboard")
  assert.strictEqual(L.pages(), 0)
  assert.strictEqual(L.home(), "", "neither is a page")
  page(L, "quick settings", "overlay", log).show(); page(L, "update", "surface", log).show()
  assert.strictEqual(L.pages(), 2)
  assert.strictEqual(L.home(), "closed")
  assert.deepStrictEqual(log, ["quick settings", "update"])
  assert.strictEqual(L.pages(), 0)
})

test("a page that must stay holds the swipe, and what is under it stays", () => {
  const L = load(), log = []
  const under = page(L, "mobile network", "surface", log), update = page(L, "update", "surface", log)
  under.show(); update.show(); update.hold = true
  assert.strictEqual(L.home(), "held")
  assert.deepStrictEqual(log, [])
  update.hold = false
  assert.strictEqual(L.home(), "closed")
})

test("the home swipe leaves pages alone while something has to be answered", () => {
  const L = load(), log = []
  const sheet = {}
  page(L, "mobile network", "surface", log).show()
  L.layerEvent("openlayer", "omarchy-polkit")
  assert.deepStrictEqual([L.pages(), L.home()], [0, "held"])
  L.layerEvent("closelayer", "omarchy-polkit")
  L.register(sheet, () => {}, "overlay", "permission sheet", false)
  assert.deepStrictEqual([L.pages(), L.home()], [0, "held"])
  L.unregister(sheet)
  assert.deepStrictEqual([L.pages(), L.home()], [1, "closed"])
  L.register(sheet, () => {}, "overlay", "permission sheet", false)
  assert.strictEqual(L.home(), "", "no page: the swipe does what it did")
})

test("a page whose close throws doesn't keep the others open; watchers hear of each change", () => {
  const L = load(), log = [], owner = {}
  let told = 0
  L.watch(owner, () => { told++ })
  page(L, "update", "surface", log).show()
  assert.strictEqual(told, 1)
  L.register({}, () => {}, "surface", "broken", () => { throw new Error("broken") })
  assert.strictEqual(L.home(), "closed")
  assert.deepStrictEqual(log, ["update"])
  assert.strictEqual(told, 3)
  L.unwatch(owner)
  L.clear()
  assert.strictEqual(told, 3)
})

let failed = 0
for (const [name, fn] of tests) {
  try { fn(); console.log("ok - back link: " + name) } catch (e) { failed++; console.log("not ok - back link: " + name + "\n  " + (e.stack || e)) }
}
process.exit(failed ? 1 : 0)
