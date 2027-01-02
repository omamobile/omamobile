// SPDX-License-Identifier: MIT
pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "MobileNetworkModel.js" as Model
import "Readable.js" as Readable

// The eSIM page, a page of the Mobile network panel (MobileNetwork.qml
// shows it in its own window, so the activation code's field keeps the
// panel's on-screen keyboard handling): the profiles on the eSIM chip,
// Add eSIM (a carrier's activation code, pasted, typed or read from a QR
// code by the main rear camera, in the newest photo, the newest screenshot
// or an area of the screen), and per profile
// on and off, Rename and Delete. Opened from the SIM line on Mobile
// network, the Mobile data tile with no modem, or
// `omarchy-shell shell summon omamobile.mobilenetwork '{"page":"esim"}'`.
//
// Everything goes through `omamobile-mobile-network esim VERB` (bin/),
// which relays omamobile-modem-sit's eSIM helper under pkexec: probe, info
// and list read without a PIN; download, enable, disable, nickname and
// delete ask for the owner's PIN (polkit). The helper's events come back as
// JSON lines on stdout; what the page answers (the activation code, the
// preview's answer, a cancel, the delete confirmation, the new name) goes
// to the helper's stdin as JSON lines, never on a command line here. The QR
// buttons (hidden without zbarimg; Screen without grim and slurp; Camera
// without the camera scan's libraries or a back camera) run
// `omamobile-mobile-network esim qr SOURCE`, which prints the code for the
// field and nothing else; the page fills the field only with a code that
// passes the model's check, and logs nothing. While Screen or Camera runs,
// the window steps aside (capturing) so the owner can drag over a QR code in
// an email or a web page, or see the camera's viewfinder window. probe
// runs when the page opens and every 3 s while it shows and nothing else
// runs; list when it opens and after every change.
//
// What the page never does: show the EID or a whole ICCID (a profile is
// its name and the last four digits), offer to erase the chip, stop the
// mobile network to free the chip, or turn a downloaded profile on by
// itself. Delete refuses an enabled profile. A download that has reached
// the chip (step 7) can't be cancelled, and closing the page then leaves
// it to finish; before that, closing the page cancels it, and closing the
// preview is "Don't install".
Item {
  id: page

  // Set by MobileNetwork.qml.
  property bool active: false
  // Model.qrTools(status): the QR buttons this phone can use.
  property var qr: ({ available: false, screen: false, camera: false })
  signal backRequested()
  signal closeRequested()
  // "Turn on the modem": the Modem switch on Mobile network.
  signal modemRequested()

  // ---------------------------------------------------------------- state

  property var probe: null          // Model.probeView
  property var list: null           // Model.profiles, the last good list
  property var listError: null      // the list's error event
  property bool denied: false       // a read refused by polkit
  property int freeKb: -1
  property string message: ""       // one line under the list after a change
  property bool messageError: false

  // The sheet over the page: "" | add | progress | preview | result |
  // actions | rename | delete.
  property string sheet: ""
  property var sheetProfile: null
  property string sheetError: ""
  property bool showCode: false
  property bool wantConfirmation: false

  // The download in progress.
  property int step: 0
  property bool cancellable: true
  property bool cancelling: false
  property string host: ""
  property var previewData: null
  property bool resultOk: false
  property var resultError: null
  property string resultProvider: ""
  property string newAid: ""
  property var aidsBefore: []
  property bool showDetail: false

  readonly property var view: Model.esimView(page.probe, page.list,
    { listError: page.listError, denied: page.denied })
  readonly property string summary: Model.esimSummary(page.probe, page.list)
  readonly property var parsed: Model.parseActivationCode(codeField.text)
  // A write waiting for a read to end (actionPending) counts as running.
  property bool actionPending: false
  readonly property bool acting: actionProc.running || page.actionPending
  readonly property bool downloading: page.acting && actionProc.verb === "download"
  // Screen's area picker or Camera's viewfinder runs: MobileNetwork.qml
  // hides the window meanwhile.
  readonly property bool capturing: qrProc.running && (qrProc.source === "screen" || qrProc.source === "camera")

  readonly property int touchSize: Math.max(44, Style.space(48))
  readonly property int pad: Style.spacing.panelPadding
  readonly property color foreground: Commons.Color.popups.text

  // ---------------------------------------------------------------- page API

  // The page comes into view: read the chip again.
  function opened() {
    denied = false
    listError = null
    message = ""
    if (!page.acting && sheet !== "progress" && sheet !== "preview") sheet = ""
    enqueue("probe")
    enqueue("info")
    enqueue("list")
  }

  // The page goes out of view (Back, the panel closing): a pending preview
  // is "Don't install", a download before the chip's step is cancelled, a
  // later one is left to finish, and what was typed is dropped.
  function closing() {
    if (qrProc.running) qrProc.running = false
    if (sheet === "preview") answerPreview(false)
    else if (downloading) cancelDownload()
    if (!page.acting) sheet = ""
    clearFields()
  }

  // One level back: a sheet first, then Mobile network.
  function goBack() {
    if (sheet !== "") cancelSheet()
    else page.backRequested()
  }

  // What the page shows, for `shell call omamobile.mobilenetwork snapshot`:
  // states and counts only, no AID, name or digits.
  function snapshot() {
    var l = page.view.list || []
    var on = 0
    for (let i = 0; i < l.length; i++) if (l[i].enabled) on++
    return { state: page.view.state, sheet: page.sheet, profiles: l.length, enabled: on,
             restart: page.view.restart === true, note: page.view.note === true, step: page.step,
             free: page.freeKb >= 0 }
  }

  // ---------------------------------------------------------------- reads

  property var queue: []

  function enqueue(verb) {
    if (queue.indexOf(verb) < 0 && readProc.verb !== verb) queue = queue.concat([verb])
    pump()
  }

  function pump() {
    if (readProc.running || page.acting || queue.length === 0) return
    var verb = queue[0]
    queue = queue.slice(1)
    readProc.verb = verb
    readProc.said = false
    readProc.command = Model.esimArgv(verb)
    readProc.running = true
  }

  function readEvent(verb, e) {
    readProc.said = true
    if (e.event === "busy") {
      // The chip is held (by sitd, or another eSIM run): the probe says
      // so, and the last list stays, greyed. The rest of the last probe
      // (the modem's word among it) stays as it was.
      page.probe = Model.probeBusy(page.probe, e.by)
    } else if (e.event === "error") {
      if (Model.permissionRefused(e)) page.denied = true
      else if (verb === "list" || verb === "probe") page.listError = e
    } else if (e.event === "result" && e.ok !== false) {
      if (verb === "probe") {
        page.probe = Model.probeView(e.data)
        page.denied = false
      } else if (verb === "list") {
        const l = Model.profiles(e.data)
        if (l !== null) {
          page.list = l
          page.listError = null
          page.findNewProfile()
        }
      } else if (verb === "info") {
        page.freeKb = Model.freeSpace(e.data)
      }
    } else if (e.event === "result" && verb === "list") {
      page.listError = { code: "lpac" }
    }
  }

  Process {
    id: readProc
    property string verb: ""
    property bool said: false
    stdout: SplitParser {
      onRead: function(line) {
        var e = Model.parseEvent(line)
        if (e) page.readEvent(readProc.verb, e)
      }
    }
    onExited: function(exitCode) {
      if (!readProc.said && exitCode !== 0 && readProc.verb === "list") page.listError = { code: "lpac" }
      readProc.verb = ""
      if (page.actionPending) page.startAction()
      else Qt.callLater(page.pump)
    }
  }

  Timer {
    interval: 3000
    running: page.active
    repeat: true
    onTriggered: if (!readProc.running && !page.acting) page.enqueue("probe")
  }

  // ---------------------------------------------------------------- changes

  // One write verb at a time. first: the JSON line the helper reads
  // before it starts (the code, the confirmation, the name), written once
  // the process runs. A read that still runs holds the helper's lock, and a
  // write started beside it would answer busy after the PIN was typed (and
  // after the activation code's field was cleared), so the write waits for
  // that read to end (readProc's onExited starts it) and no new read starts
  // meanwhile.
  function runAction(verb, aid, first) {
    if (page.acting) return false
    message = ""
    actionProc.verb = verb
    actionProc.aid = aid || ""
    actionProc.first = first || ""
    actionProc.finished = false
    actionProc.command = aid ? Model.esimArgv(verb, aid) : Model.esimArgv(verb)
    actionProc.stdinEnabled = true
    if (readProc.running) page.actionPending = true
    else startAction()
    return true
  }

  function startAction() {
    page.actionPending = false
    actionProc.running = true
  }

  function write(obj) {
    if (actionProc.running) actionProc.write(Model.esimLine(obj))
    else if (page.actionPending && obj && obj.cancel === true) {
      // Cancelled before the helper started: nothing ran, nothing to tell it.
      const verb = actionProc.verb
      page.actionPending = false
      actionProc.first = ""
      actionProc.verb = ""
      page.cancelling = false
      page.finish(verb, false, { code: "cancelled", detail: "" })
      Qt.callLater(page.pump)
    }
  }

  function actionEvent(e) {
    var verb = actionProc.verb
    if (e.event === "step") {
      page.step = Math.max(page.step, Number(e.n) || 0)
      page.cancellable = e.cancellable !== false && page.step < Model.ESIM_STEPS
      if (page.sheet !== "preview" && page.sheet !== "result") page.sheet = "progress"
    } else if (e.event === "preview") {
      page.previewData = e
      page.sheet = "preview"
    } else if (e.event === "busy") {
      actionProc.finished = true
      page.finish(verb, false, { code: e.by === "sitd" ? "busy-sitd" : "busy", detail: "" })
    } else if (e.event === "error") {
      actionProc.finished = true
      page.finish(verb, false, e)
    } else if (e.event === "result") {
      actionProc.finished = true
      page.finish(verb, e.ok !== false, e.ok !== false ? null : e, e.data)
    }
  }

  function finish(verb, ok, error, data) {
    if (verb === "download") {
      page.resultOk = ok
      page.resultError = error
      page.resultProvider = ok ? String((data && data.provider) || (page.previewData && page.previewData.provider) || "") : ""
      page.newAid = ok && data && Model.aidValid(data.aid) ? String(data.aid).toUpperCase() : ""
      page.showDetail = false
      if (!page.active && error && error.code === "cancelled") page.sheet = ""
      else page.sheet = "result"
      return
    }
    if (ok) {
      page.messageError = false
      page.message = verb === "delete" ? "Deleted."
        : verb === "nickname" ? "Renamed."
        : verb === "enable" ? (page.view.note === true ? "Turned on. It gives service once the mobile network supports the eSIM." : "Turned on. Restart to use it.")
        : verb === "disable" ? (page.view.note === true ? "Turned off." : "Turned off. Restart to use the change.") : ""
      if (page.sheet === "rename" || page.sheet === "delete") page.sheet = ""
      return
    }
    page.messageError = true
    page.message = error && error.code === "busy-sitd"
      ? "The eSIM is in use by the mobile network; profiles can't be changed while it runs."
      : error && error.code === "busy" ? "Another eSIM operation is running."
      : Model.errorText(error)
    if (page.sheet === "rename" || page.sheet === "delete") page.sheetError = page.message
  }

  Process {
    id: actionProc
    property string verb: ""
    property string aid: ""
    property string first: ""
    property bool finished: false
    stdinEnabled: true
    stdout: SplitParser {
      onRead: function(line) {
        var e = Model.parseEvent(line)
        if (e) page.actionEvent(e)
      }
    }
    onStarted: {
      if (actionProc.first !== "") actionProc.write(actionProc.first)
      actionProc.first = ""
    }
    onExited: function(exitCode) {
      var verb = actionProc.verb
      if (!actionProc.finished)
        page.finish(verb, false, exitCode === 126 || exitCode === 127 ? { stage: "auth", code: "refused", detail: "" }
                                                                      : { code: "lpac", detail: "" })
      actionProc.verb = ""
      page.cancelling = false
      if (verb === "download" || verb === "delete") page.enqueue("info")
      page.enqueue("list")
      page.enqueue("probe")
    }
  }

  function setProfileEnabled(profile, on) {
    if (!profile || page.view.readOnly) return
    runAction(on ? "enable" : "disable", profile.aid)
  }

  function startDownload() {
    var p = Model.parseActivationCode(codeField.text)
    if (!p.ok) { sheetError = p.error; return }
    var conf = confirmField.text.trim()
    if ((wantConfirmation || p.confirm) && !Model.confirmationValid(conf)) {
      sheetError = "Type the confirmation code your carrier gave you."
      return
    }
    var line = { code: p.code }
    if (wantConfirmation || p.confirm) line.confirmation = conf
    clearFields()
    step = 0
    cancellable = true
    cancelling = false
    host = p.host
    previewData = null
    resultError = null
    resultOk = false
    newAid = ""
    aidsBefore = (list || []).map(function(x) { return x.aid })
    sheetError = ""
    if (runAction("download", "", Model.esimLine(line))) sheet = "progress"
    else sheetError = "Another eSIM operation is running."
  }

  function cancelDownload() {
    if (!downloading || !cancellable || step >= Model.ESIM_STEPS) return
    cancelling = true
    write({ cancel: true })
  }

  function answerPreview(accept) {
    write({ preview: accept ? "accept" : "reject" })
    previewData = accept ? previewData : null
    sheet = "progress"
  }

  // After a download, the new profile is the one the last list didn't have.
  function findNewProfile() {
    if (!resultOk || newAid !== "" || !list) return
    for (let i = 0; i < list.length; i++)
      if (aidsBefore.indexOf(list[i].aid) < 0) { newAid = list[i].aid; return }
  }

  function renameProfile() {
    var name = Model.validateNickname(nicknameField.text)
    if (name === null) { sheetError = "A name of 1 to 64 letters, digits or spaces."; return }
    sheetError = ""
    nicknameField.focus = false
    if (!runAction("nickname", sheetProfile.aid, Model.esimLine({ nickname: name }))) sheetError = "Another eSIM operation is running."
  }

  function deleteProfile() {
    if (!sheetProfile || sheetProfile.enabled) return
    sheetError = ""
    if (!runAction("delete", sheetProfile.aid, Model.esimLine({ confirm: "delete" }))) sheetError = "Another eSIM operation is running."
  }

  // ---------------------------------------------------------------- sheets

  function openAdd() {
    if (view.readOnly && view.state !== "empty") return
    clearFields()
    sheetError = ""
    showCode = false
    wantConfirmation = false
    sheet = "add"
  }

  function openActions(profile) {
    if (!profile || view.readOnly) return
    sheetProfile = profile
    sheetError = ""
    sheet = "actions"
  }

  function openRename() {
    sheetError = ""
    nicknameField.text = sheetProfile ? sheetProfile.nickname : ""
    sheet = "rename"
    Qt.callLater(function() { nicknameField.forceActiveFocus() })
  }

  function openDelete() {
    sheetError = ""
    sheet = "delete"
  }

  function cancelSheet() {
    if (sheet === "preview") { answerPreview(false); return }
    if (sheet === "progress") { cancelDownload(); return }
    if (page.acting && (sheet === "rename" || sheet === "delete")) return
    if (qrProc.running) qrProc.running = false
    sheet = ""
    sheetError = ""
    clearFields()
  }

  function clearFields() {
    codeField.text = ""
    confirmField.text = ""
    nicknameField.text = ""
    codeField.focus = false
    confirmField.focus = false
    nicknameField.focus = false
    showCode = false
  }

  // Paste: the clipboard as the user (wl-paste), straight into the
  // hidden field.
  Process {
    id: pasteProc
    command: ["wl-paste", "-n", "-t", "text"]
    stdout: StdioCollector { id: pasteOut; waitForEnd: true }
    onExited: {
      codeField.text = String(pasteOut.text || "").trim().slice(0, 300)
      var p = Model.parseActivationCode(codeField.text)
      page.sheetError = codeField.text === "" ? "The clipboard has no text." : p.ok ? "" : p.error
      if (p.ok && p.confirm) page.wantConfirmation = true
    }
  }

  // A QR code: the relay decodes it (see the header) and prints one line;
  // only a code that passes parseActivationCode reaches the hidden field,
  // and only while the Add sheet is still the one showing.
  function scanQr(source) {
    if (qrProc.running || pasteProc.running || sheet !== "add" || !qr.available) return
    if (source === "screen" && !qr.screen) return
    if (source === "camera" && !qr.camera) return
    sheetError = ""
    codeField.focus = false
    confirmField.focus = false
    qrProc.source = source
    qrProc.command = Model.qrArgv(source)
    qrProc.running = true
  }

  Process {
    id: qrProc
    property string source: ""
    stdout: StdioCollector { id: qrOut; waitForEnd: true }
    onExited: {
      var r = Model.qrResult(qrOut.text, qrProc.source)
      qrProc.source = ""
      if (page.sheet !== "add" || !page.active) return
      if (r.ok) {
        codeField.text = r.code
        page.sheetError = ""
        if (r.confirm) page.wantConfirmation = true
      } else {
        page.sheetError = r.error
      }
    }
  }

  // ---------------------------------------------------------------- surface

  Item {
    id: headerRow
    objectName: "esimHeader"
    anchors.top: parent.top
    anchors.left: parent.left
    anchors.right: parent.right
    height: page.touchSize

    GlyphTap {
      id: backButton
      objectName: "esimBack"
      anchors.left: parent.left
      anchors.verticalCenter: parent.verticalCenter
      glyph: "󰁍"
      onTapped: page.goBack()
    }

    Text {
      anchors.left: backButton.right
      anchors.leftMargin: Style.spacing.lg
      anchors.right: closeButton.left
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: "eSIM"
      color: page.foreground
      font.family: Style.font.family
      font.pixelSize: Style.font.title
      font.bold: true
      elide: Text.ElideRight
    }

    GlyphTap {
      id: closeButton
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      glyph: "󰅖"
      onTapped: page.closeRequested()
    }
  }

  Flickable {
    id: flick
    anchors.top: headerRow.bottom
    anchors.topMargin: Style.spacing.lg
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    contentHeight: column.implicitHeight
    clip: true
    boundsBehavior: Flickable.StopAtBounds

    Column {
      id: column
      width: flick.width
      spacing: Style.spacing.xl

      Text {
        width: parent.width
        textFormat: Text.PlainText
        text: "eSIM chip" + (page.freeKb >= 0 ? "  ·  free space " + page.freeKb + " KB" : "")
        color: page.foreground
        opacity: 0.8
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        wrapMode: Text.Wrap
      }

      // ---------- The state, when it isn't just the list
      Column {
        width: parent.width
        spacing: Style.spacing.md
        visible: page.view.title !== ""

        Text {
          width: parent.width
          objectName: "esimState"
          textFormat: Text.PlainText
          text: page.view.title
          color: page.view.state === "denied" || page.view.state === "error" ? Commons.Color.urgent : page.foreground
          font.family: Style.font.family
          font.pixelSize: Style.font.title
          font.bold: true
          wrapMode: Text.Wrap
        }
        Text {
          width: parent.width
          visible: text !== ""
          textFormat: Text.PlainText
          text: page.view.body || ""
          color: page.foreground
          opacity: 0.8
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }
      }

      SheetAction {
        width: parent.width
        visible: page.view.retry === true
        label: "Retry"
        onTapped: page.opened()
      }

      SheetAction {
        width: parent.width
        visible: page.view.modemLink === true
        label: "Modem switch"
        onTapped: page.modemRequested()
      }

      // ---------- Profiles
      SectionLabel {
        visible: page.view.list.length > 0
        text: "PROFILES"
      }

      Repeater {
        model: page.view.list
        delegate: ProfileRow {
          id: profileDelegate
          required property var modelData
          profile: profileDelegate.modelData
          readOnly: page.view.readOnly || page.acting
          onOpenRequested: page.openActions(profileDelegate.modelData)
          onToggleRequested: page.setProfileEnabled(profileDelegate.modelData, !profileDelegate.modelData.enabled)
        }
      }

      SheetAction {
        objectName: "esimAdd"
        width: parent.width
        visible: page.view.add === true
        enabled: !page.acting
        label: "Add eSIM"
        primary: true
        onTapped: page.openAdd()
      }

      Text {
        width: parent.width
        visible: page.view.note && (page.view.state === "profiles" || page.view.state === "empty" || page.view.state === "busy-sitd")
        textFormat: Text.PlainText
        text: "Profiles on the chip don't give service yet: mobile network support is coming."
        color: page.foreground
        opacity: 0.7
        font.family: Style.font.family
        font.pixelSize: Readable.px(Style.font.caption)
        wrapMode: Text.Wrap
      }

      Text {
        width: parent.width
        visible: text !== ""
        textFormat: Text.PlainText
        text: page.message
        color: page.messageError ? Commons.Color.urgent : page.foreground
        font.family: Style.font.family
        font.pixelSize: Readable.px(Style.font.caption)
        wrapMode: Text.Wrap
      }

      // ---------- Restart needed (the helper's marker after on or off)
      BorderSurface {
        objectName: "esimRestart"
        width: parent.width
        visible: page.view.restart === true
        height: visible ? restartRow.implicitHeight + Style.spacing.lg * 2 : 0
        radius: Style.cornerRadius
        color: Util.alpha(Commons.Color.accent, Style.selectedFillAlpha)
        borderSpec: Border.controlSpec("selected", page.foreground, Commons.Color.accent)

        Row {
          id: restartRow
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.margins: Style.spacing.lg
          anchors.verticalCenter: parent.verticalCenter
          spacing: Style.spacing.lg

          Text {
            width: parent.width - restartButton.width - parent.spacing
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: {
              var l = page.view.list || []
              for (let i = 0; i < l.length; i++) if (l[i].enabled) return "Restart to switch to " + Model.profileTitle(l[i])
              return "Restart to use the change"
            }
            color: page.foreground
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            wrapMode: Text.Wrap
          }

          SheetAction {
            id: restartButton
            width: Style.space(110)
            label: "Restart"
            primary: true
            onTapped: Quickshell.execDetached(Model.REBOOT_ARGV)
          }
        }
      }
    }
  }

  // ---------------------------------------------------------------- the sheet

  Rectangle {
    anchors.fill: parent
    visible: page.sheet !== ""
    color: Commons.Color.menu.scrim

    // A tap beside the sheet closes it (the preview: Don't install), but
    // never cancels a download: that is the Cancel button's alone.
    MouseArea {
      anchors.fill: parent
      onClicked: if (page.sheet !== "progress") page.cancelSheet()
    }
  }

  BorderSurface {
    id: sheetCard
    objectName: "esimSheet"
    visible: page.sheet !== ""
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    height: Math.min(page.height, sheetContent.implicitHeight + sheetCard.contentTopInset + sheetCard.contentBottomInset)
    color: Commons.Color.popups.background
    borderSpec: Border.surfaceSpec("popups", "border", Commons.Color.popups.border, Math.max(1, Style.space(2)))
    radius: Style.cornerRadius
    padding: page.pad

    MouseArea { anchors.fill: parent }

    Column {
      id: sheetContent
      anchors.fill: parent
      anchors.topMargin: sheetCard.contentTopInset
      anchors.rightMargin: sheetCard.contentRightInset
      anchors.bottomMargin: sheetCard.contentBottomInset
      anchors.leftMargin: sheetCard.contentLeftInset
      spacing: Style.spacing.xl

      Text {
        width: parent.width
        objectName: "esimSheetTitle"
        textFormat: Text.PlainText
        text: {
          switch (page.sheet) {
          case "add": return "Add eSIM"
          case "progress": return "Installing eSIM" + (page.step > 0 ? "  ·  Step " + page.step + " of " + Model.ESIM_STEPS : "")
          case "preview": return "Install this eSIM?"
          case "result": return page.resultOk ? (page.resultProvider || "The eSIM profile") + " installed."
                                              : page.resultError && page.resultError.code === "cancelled" ? "Cancelled. Nothing was installed."
                                              : Model.errorText(page.resultError)
          case "actions": return Model.profileTitle(page.sheetProfile)
          case "rename": return "Rename " + Model.profileTitle(page.sheetProfile)
          case "delete": return "Delete " + Model.profileTitle(page.sheetProfile)
                                + (page.sheetProfile && page.sheetProfile.tail ? "  ·  ends in " + page.sheetProfile.tail : "") + "?"
          }
          return ""
        }
        color: page.foreground
        font.family: Style.font.family
        font.pixelSize: Style.font.title
        font.bold: true
        wrapMode: Text.Wrap
      }

      Text {
        width: parent.width
        visible: text !== ""
        textFormat: Text.PlainText
        text: page.sheetError
        color: Commons.Color.urgent
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        wrapMode: Text.Wrap
      }

      // ---------- add: the activation code
      Row {
        visible: page.sheet === "add"
        width: parent.width
        height: visible ? page.touchSize : 0
        spacing: Style.spacing.lg

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: "Paste code"
          enabled: !pasteProc.running
          onTapped: pasteProc.running = true
        }

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: "Enter manually"
          onTapped: codeField.forceActiveFocus()
        }
      }

      // ---------- add: a QR code, only where zbarimg is (status.esim.qr)
      Text {
        width: parent.width
        visible: page.sheet === "add" && page.qr.available && page.height >= 640
        textFormat: Text.PlainText
        text: page.qr.camera ? "Or scan the carrier's QR code: Camera reads it live."
            : page.qr.screen ? "Or scan the carrier's QR code. For Screen, drag over the code; a tap cancels."
            : "Or scan the carrier's QR code."
        color: page.foreground
        opacity: 0.7
        font.family: Style.font.family
        font.pixelSize: Readable.px(Style.font.caption)
        wrapMode: Text.Wrap
      }

      // Four buttons don't fit one row at 480 px ("Screenshot" was cut):
      // two rows of two then, Camera first; on its side, one row.
      Grid {
        id: qrRow
        objectName: "esimQr"
        visible: page.sheet === "add" && page.qr.available
        width: parent.width
        height: visible ? implicitHeight : 0
        spacing: Style.spacing.lg
        readonly property int count: Model.qrCount(page.qr)
        columns: count > 3 && (width - spacing * 3) / 4 < page.touchSize * 3 ? 2 : Math.max(1, count)
        readonly property real cell: (width - spacing * (columns - 1)) / columns

        SheetAction {
          visible: page.qr.camera
          width: qrRow.cell
          glyph: "󰄀"
          label: "Camera"
          Accessible.name: "Scan QR with the camera"
          enabled: !qrProc.running && !pasteProc.running
          onTapped: page.scanQr("camera")
        }

        SheetAction {
          width: qrRow.cell
          glyph: "󰐲"
          label: "Photo"
          Accessible.name: "Scan QR from the newest photo"
          enabled: !qrProc.running && !pasteProc.running
          onTapped: page.scanQr("photo")
        }

        SheetAction {
          width: qrRow.cell
          glyph: "󰐲"
          label: "Screenshot"
          Accessible.name: "Scan QR from the newest screenshot"
          enabled: !qrProc.running && !pasteProc.running
          onTapped: page.scanQr("screenshot")
        }

        SheetAction {
          visible: page.qr.screen
          width: qrRow.cell
          glyph: "󰐲"
          label: "Screen"
          Accessible.name: "Scan QR from the screen"
          enabled: !qrProc.running && !pasteProc.running
          onTapped: page.scanQr("screen")
        }
      }

      Item {
        visible: page.sheet === "add"
        width: parent.width
        height: visible ? page.touchSize : 0

        TextField {
          id: codeField
          objectName: "esimCode"
          anchors.left: parent.left
          anchors.right: codeEye.left
          anchors.rightMargin: Style.spacing.lg
          anchors.top: parent.top
          anchors.bottom: parent.bottom
          verticalAlignment: TextInput.AlignVCenter
          font.pixelSize: Style.font.body
          foreground: page.foreground
          placeholderText: "Activation code (LPA:1$…)"
          password: !page.showCode
          maximumLength: 300
          inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase | Qt.ImhPreferLowercase
          onTextEdited: {
            page.sheetError = ""
            var p = Model.parseActivationCode(text)
            if (p.ok && p.confirm) page.wantConfirmation = true
          }
          onAccepted: page.startDownload()
          Keys.onEscapePressed: page.cancelSheet()
        }

        GlyphTap {
          id: codeEye
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          glyph: page.showCode ? "󰈉" : "󰈈"
          onTapped: page.showCode = !page.showCode
        }
      }

      Text {
        width: parent.width
        visible: page.sheet === "add" && page.parsed.ok
        textFormat: Text.PlainText
        text: page.parsed.ok ? (page.showCode ? "From " + page.parsed.host : page.parsed.masked) : ""
        color: page.foreground
        opacity: 0.7
        font.family: Style.font.family
        font.pixelSize: Readable.px(Style.font.caption)
        elide: Text.ElideRight
      }

      Item {
        visible: page.sheet === "add"
        width: parent.width
        height: visible ? Math.max(page.touchSize, confirmText.implicitHeight) : 0
        Accessible.role: Accessible.CheckBox
        Accessible.name: confirmText.text
        Accessible.checked: page.wantConfirmation

        Text {
          id: confirmText
          anchors.left: parent.left
          anchors.right: confirmSwitch.left
          anchors.rightMargin: Style.spacing.lg
          anchors.verticalCenter: parent.verticalCenter
          textFormat: Text.PlainText
          text: "I have a confirmation code"
          color: page.foreground
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }

        MouseArea {
          anchors.fill: parent
          onClicked: page.wantConfirmation = !page.wantConfirmation || (page.parsed.ok && page.parsed.confirm)
        }

        ToggleSwitch {
          id: confirmSwitch
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          checked: page.wantConfirmation
          interactive: false
        }
      }

      TextField {
        id: confirmField
        visible: page.sheet === "add" && page.wantConfirmation
        width: parent.width
        height: visible ? page.touchSize : 0
        verticalAlignment: TextInput.AlignVCenter
        font.pixelSize: Style.font.body
        foreground: page.foreground
        placeholderText: "Confirmation code"
        password: true
        maximumLength: 32
        inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
        onTextEdited: page.sheetError = ""
        onAccepted: page.startDownload()
        Keys.onEscapePressed: page.cancelSheet()
      }

      Row {
        visible: page.sheet === "add"
        width: parent.width
        height: visible ? page.touchSize : 0
        spacing: Style.spacing.lg
        layoutDirection: Qt.RightToLeft

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: "Download"
          primary: true
          enabled: page.parsed.ok && !page.acting
          onTapped: page.startDownload()
        }

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: "Cancel"
          onTapped: page.cancelSheet()
        }
      }

      // ---------- progress: the seven steps
      Column {
        visible: page.sheet === "progress"
        width: parent.width
        spacing: Style.spacing.md

        Repeater {
          model: page.sheet === "progress" ? Model.stepList(page.step, page.host) : []
          delegate: Text {
            id: stepDelegate
            required property var modelData
            width: parent ? parent.width : 0
            textFormat: Text.PlainText
            text: (stepDelegate.modelData.done ? "✓  " : stepDelegate.modelData.current ? "…  " : "    ") + stepDelegate.modelData.label
            color: page.foreground
            opacity: stepDelegate.modelData.done || stepDelegate.modelData.current ? 1 : 0.5
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            font.bold: stepDelegate.modelData.current
            wrapMode: Text.Wrap
          }
        }

        Text {
          width: parent.width
          visible: page.step === 0
          textFormat: Text.PlainText
          text: "Waiting for your PIN…"
          color: page.foreground
          opacity: 0.7
          font.family: Style.font.family
          font.pixelSize: Readable.px(Style.font.caption)
        }

        Text {
          width: parent.width
          visible: page.step >= Model.ESIM_STEPS
          textFormat: Text.PlainText
          text: "Installing on the chip, can't stop now; don't lock the phone."
          color: page.foreground
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.Wrap
        }
      }

      SheetAction {
        visible: page.sheet === "progress"
        width: parent.width
        label: page.cancelling ? "Cancelling…" : "Cancel"
        enabled: page.downloading && page.cancellable && !page.cancelling && page.step < Model.ESIM_STEPS
        onTapped: page.cancelDownload()
      }

      // ---------- preview: what the carrier's server offers
      Text {
        width: parent.width
        visible: page.sheet === "preview"
        textFormat: Text.PlainText
        text: Model.previewText(page.previewData) + "\nIt stays off until you turn it on."
        color: page.foreground
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        wrapMode: Text.Wrap
      }

      Row {
        visible: page.sheet === "preview"
        width: parent.width
        height: visible ? page.touchSize : 0
        spacing: Style.spacing.lg
        layoutDirection: Qt.RightToLeft

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: "Install"
          primary: true
          onTapped: page.answerPreview(true)
        }

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: "Don't install"
          onTapped: page.answerPreview(false)
        }
      }

      // ---------- result
      Text {
        width: parent.width
        visible: page.sheet === "result" && page.resultOk
        textFormat: Text.PlainText
        text: "It stays off until you turn it on." + (page.view.note ? " Profiles on the chip don't give service yet: mobile network support is coming." : "")
        color: page.foreground
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        wrapMode: Text.Wrap
      }

      Text {
        width: parent.width
        visible: page.sheet === "result" && page.showDetail && !!page.resultError && !!page.resultError.detail
        textFormat: Text.PlainText
        text: page.resultError ? String(page.resultError.detail || "") : ""
        color: page.foreground
        opacity: 0.7
        font.family: Style.font.family
        font.pixelSize: Readable.px(Style.font.caption)
        wrapMode: Text.Wrap
      }

      SheetAction {
        visible: page.sheet === "result" && page.resultOk
        width: parent.width
        label: "Turn on"
        primary: true
        enabled: page.newAid !== "" && !page.acting && !page.view.readOnly
        onTapped: {
          page.sheet = ""
          page.runAction("enable", page.newAid)
        }
      }

      SheetAction {
        visible: page.sheet === "result" && !page.resultOk && Model.offerWifi(page.resultError)
        width: parent.width
        label: "Connect to Wi-Fi"
        onTapped: {
          page.sheet = ""
          page.closeRequested()
          Quickshell.execDetached(["omarchy-shell", "shell", "summon", "omamobile.quicksettings", "{\"page\":\"wifi\"}"])
        }
      }

      Row {
        visible: page.sheet === "result" && !page.resultOk
        width: parent.width
        height: visible ? page.touchSize : 0
        spacing: Style.spacing.lg
        layoutDirection: Qt.RightToLeft

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: "Try again"
          primary: true
          onTapped: page.openAdd()
        }

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: page.showDetail ? "Hide details" : "Details"
          enabled: !!page.resultError && !!page.resultError.detail
          onTapped: page.showDetail = !page.showDetail
        }
      }

      SheetAction {
        visible: page.sheet === "result"
        width: parent.width
        label: "Done"
        onTapped: page.cancelSheet()
      }

      // ---------- actions: Rename, Delete, Cancel
      SheetAction {
        visible: page.sheet === "actions"
        width: parent.width
        label: "Rename"
        onTapped: page.openRename()
      }

      SheetAction {
        visible: page.sheet === "actions"
        width: parent.width
        label: "Delete"
        danger: true
        onTapped: page.openDelete()
      }

      SheetAction {
        visible: page.sheet === "actions"
        width: parent.width
        label: "Cancel"
        onTapped: page.cancelSheet()
      }

      // ---------- rename
      TextField {
        id: nicknameField
        visible: page.sheet === "rename"
        width: parent.width
        height: visible ? page.touchSize : 0
        verticalAlignment: TextInput.AlignVCenter
        font.pixelSize: Style.font.body
        foreground: page.foreground
        placeholderText: "Name"
        maximumLength: 64
        inputMethodHints: Qt.ImhNoPredictiveText
        onTextEdited: page.sheetError = ""
        onAccepted: page.renameProfile()
        Keys.onEscapePressed: page.cancelSheet()
      }

      Row {
        visible: page.sheet === "rename"
        width: parent.width
        height: visible ? page.touchSize : 0
        spacing: Style.spacing.lg
        layoutDirection: Qt.RightToLeft

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: page.acting ? "Saving…" : "Save"
          primary: true
          enabled: Model.validateNickname(nicknameField.text) !== null && !page.acting
          onTapped: page.renameProfile()
        }

        SheetAction {
          width: (parent.width - parent.spacing) / 2
          label: "Cancel"
          enabled: !page.acting
          onTapped: page.cancelSheet()
        }
      }

      // ---------- delete: Cancel on the left, the red Delete apart on the right
      Text {
        width: parent.width
        visible: page.sheet === "delete"
        textFormat: Text.PlainText
        text: "This removes the profile from the chip. The carrier's QR code usually can't be used again."
        color: page.foreground
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        wrapMode: Text.Wrap
      }

      Item {
        visible: page.sheet === "delete"
        width: parent.width
        height: visible ? page.touchSize : 0

        SheetAction {
          anchors.left: parent.left
          width: parent.width * 0.38
          label: "Cancel"
          enabled: !page.acting
          onTapped: page.cancelSheet()
        }

        SheetAction {
          objectName: "esimDelete"
          anchors.right: parent.right
          width: parent.width * 0.38
          label: page.sheetProfile && page.sheetProfile.enabled ? "Turn it off first"
            : page.acting ? "Deleting…" : "Delete"
          danger: true
          enabled: !!page.sheetProfile && !page.sheetProfile.enabled && !page.acting
          onTapped: page.deleteProfile()
        }
      }
    }
  }

  // ---------------------------------------------------------------- pieces

  // Inline components have their own scope: no `page` in here.
  component SectionLabel: Text {
    width: parent ? parent.width : 0
    topPadding: Style.spacing.md
    textFormat: Text.PlainText
    color: Commons.Color.popups.text
    opacity: 0.7
    font.family: Style.font.family
    font.pixelSize: Readable.px(Style.font.caption)
    font.bold: true
  }

  // One profile: its name and "provider · ends in 1234", and its on/off
  // switch. A tap or a long press on the text opens Rename and Delete; the
  // switch turns it on or off. Read-only rows (the mobile network holds
  // the chip, or a change runs) are greyed and do nothing.
  component ProfileRow: Item {
    id: rowItem
    property var profile: null
    property bool readOnly: false
    signal openRequested()
    signal toggleRequested()
    width: parent ? parent.width : 0
    height: Math.max(Math.max(44, Style.space(48)), rowText.implicitHeight + Style.spacing.md * 2)
    opacity: readOnly ? 0.55 : 1
    Accessible.role: Accessible.CheckBox
    Accessible.name: Model.profileTitle(rowItem.profile)
    Accessible.checked: !!rowItem.profile && rowItem.profile.enabled

    Text {
      id: rowGlyph
      anchors.left: parent.left
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: String.fromCodePoint(0xF04A7)
      color: rowItem.profile && rowItem.profile.enabled ? Commons.Color.accent : Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.iconLarge
    }

    Column {
      id: rowText
      anchors.left: rowGlyph.right
      anchors.leftMargin: Style.spacing.lg
      anchors.right: rowSwitch.left
      anchors.rightMargin: Style.spacing.lg
      anchors.verticalCenter: parent.verticalCenter
      Text {
        width: parent.width
        textFormat: Text.PlainText
        text: Model.profileTitle(rowItem.profile)
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        elide: Text.ElideRight
      }
      Text {
        width: parent.width
        visible: text !== ""
        textFormat: Text.PlainText
        text: Model.profileSubtitle(rowItem.profile)
        color: Commons.Color.popups.text
        opacity: 0.7
        font.family: Style.font.family
        font.pixelSize: Readable.px(Style.font.caption)
        elide: Text.ElideRight
      }
    }

    MouseArea {
      anchors.left: parent.left
      anchors.right: rowSwitch.left
      anchors.top: parent.top
      anchors.bottom: parent.bottom
      enabled: !rowItem.readOnly
      onClicked: rowItem.openRequested()
      onPressAndHold: rowItem.openRequested()
    }

    ToggleSwitch {
      id: rowSwitch
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      checked: !!rowItem.profile && rowItem.profile.enabled
      interactive: false
    }

    MouseArea {
      anchors.fill: rowSwitch
      anchors.margins: -Style.spacing.md
      enabled: !rowItem.readOnly
      onClicked: rowItem.toggleRequested()
    }
  }
}
