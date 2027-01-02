import QtQuick

// Stand-in for Omarchy's Commons.Translations (shell/Commons/Translations.qml):
// the plugin's English catalog (directory/en.json), read once, with the same
// t() and tn() and the same fallbacks (the key itself, or the caller's
// English). The tests run in English; test/i18n-catalogs.py checks the other
// languages' files. Reading a local file needs QML_XHR_ALLOW_FILE_READ=1,
// which the scripts that load a translated plugin set.
QtObject {
  id: root

  property var directory: ""
  readonly property string language: "en"
  readonly property string directoryPath: String(directory).replace(/^file:\/\//, "").replace(/\/+$/, "")
  readonly property var strings: load(directoryPath)

  function load(path) {
    if (!path) return ({})
    try {
      var request = new XMLHttpRequest()
      request.open("GET", "file://" + path + "/en.json", false)
      request.send()
      var parsed = JSON.parse(request.responseText || "{}")
      return (parsed && typeof parsed === "object" && !Array.isArray(parsed)) ? parsed : ({})
    } catch (e) {
      return ({})
    }
  }

  function t(key, fallback) {
    var value = root.strings[key]
    if (value && typeof value === "object") value = value.other
    if (typeof value === "string" && value.length > 0) return value
    return fallback !== undefined ? fallback : key
  }

  // English plurals: "one" for 1, "other" otherwise.
  function tn(key, count, fallback) {
    var value = root.strings[key]
    if (value && typeof value === "object") value = Number(count) === 1 ? (value.one || value.other) : value.other
    if (typeof value === "string" && value.length > 0) return value
    return fallback !== undefined ? fallback : key
  }
}
