// SPDX-License-Identifier: MIT
// Types into the home screen's sheets as an on-screen keyboard with word
// prediction does (test/home-typing): the old text is deleted, the new word
// stays the input method's composing text (QInputMethodEvent's preedit, which
// a field shows but keeps out of `text`), and the sheet's button is tapped.
#include <QtGui>
#include <QtNetwork>
#include <QtQml>
#include <QtQuick>
#include <QtTest>

static QQuickView *view;
static QString asked;  // the place the geocoder was asked for
static bool placeKnown = true;
static int failed = 0;

static void check(const char *name, bool good, const QString &got) {
  printf("%s - %s%s\n", good ? "ok" : "not ok", name, good ? "" : qPrintable(" (got: " + got + ")"));
  failed += !good;
}

// open-meteo.com's geocoder is answered here; nothing leaves the machine.
struct Net : QNetworkAccessManager {
  quint16 port;
  Net(quint16 p, QObject *parent) : QNetworkAccessManager(parent), port(p) {}
  QNetworkReply *createRequest(Operation op, const QNetworkRequest &r, QIODevice *d) override {
    asked = QUrlQuery(r.url()).queryItemValue("name", QUrl::FullyDecoded);
    QNetworkRequest local(QUrl(QString("http://127.0.0.1:%1/").arg(port)));
    return QNetworkAccessManager::createRequest(op, local, d);
  }
};
struct NetFactory : QQmlNetworkAccessManagerFactory {
  quint16 port = 0;
  QNetworkAccessManager *create(QObject *parent) override { return new Net(port, parent); }
};

template <typename F> static QQuickItem *find(QQuickItem *from, F is) {
  if (!from->isVisible()) return nullptr;
  if (is(from)) return from;
  for (QQuickItem *child : from->childItems())
    if (QQuickItem *hit = find(child, is)) return hit;
  return nullptr;
}
static QObject *home() { return view->rootObject()->findChild<QObject *>("home"); }
static bool isField(QQuickItem *i) { return i->inherits("QQuickTextInput") || i->inherits("QQuickTextEdit"); }
static QQuickItem *field(const QString &text) {
  return find(view->contentItem(), [&](QQuickItem *i) { return isField(i) && i->property("text").toString() == text; });
}

static void open(const char *sheet, const char *type, const char *config) {
  asked.clear();
  QMetaObject::invokeMethod(view->rootObject(), "open", Q_ARG(QVariant, sheet), Q_ARG(QVariant, type), Q_ARG(QVariant, config));
  QTest::qWait(50);
}
static void erase(QQuickItem *f) {
  f->forceActiveFocus();
  const int n = f->property("text").toString().size();
  f->setProperty("cursorPosition", n);
  QInputMethodEvent e;
  e.setCommitString("", -n, n);
  QCoreApplication::sendEvent(f, &e);
}
static void compose(QQuickItem *f, const QString &word) {
  f->forceActiveFocus();
  for (int i = 1; i <= word.size(); i++) {
    QInputMethodEvent e(word.left(i), {{QInputMethodEvent::Cursor, i, 1}});
    QCoreApplication::sendEvent(f, &e);
  }
}
static void commit(QQuickItem *f, const QString &text) {
  QInputMethodEvent e;
  e.setCommitString(text);
  QCoreApplication::sendEvent(f, &e);
}
static QQuickItem *button(const char *label, const char *by = "label") {
  return find(view->contentItem(), [&](QQuickItem *i) { return i->property(by).toString() == QString::fromUtf8(label); });
}
static bool shows(const char *label) { return button(label); }
static void tap(const char *label, const char *by = "label") {
  QQuickItem *b = button(label, by);
  if (!b) qFatal("no button %s", label);
  QTest::mouseClick(view, Qt::LeftButton, {}, b->mapToScene(QPointF(b->width() / 2, b->height() / 2)).toPoint());
  QTest::qWait(20);
}
static QString saved() { return home()->property("saved").toString(); }
static void waitSaved() { (void)QTest::qWaitFor([] { return !saved().isEmpty(); }, 2000); }
static QJsonValue savedValue(const char *key) { return QJsonDocument::fromJson(saved().toUtf8()).object().value(QLatin1String(key)); }

static const char *OLD_TOWN = R"({"enabled":true,"useLocation":true,"place":"Old Town","latitude":10.5,"longitude":20.5})";

int main(int argc, char **argv) {
  setvbuf(stdout, nullptr, _IOLBF, 0);
  QGuiApplication app(argc, argv);
  QTcpServer server;
  if (!server.listen(QHostAddress::LocalHost)) qFatal("no local server");
  QObject::connect(&server, &QTcpServer::newConnection, [&] {
    QTcpSocket *s = server.nextPendingConnection();
    QObject::connect(s, &QTcpSocket::readyRead, [s] {
      if (!s->readAll().endsWith("\r\n\r\n")) return;
      const QByteArray body = placeKnown ? R"({"results":[{"name":"Example Town","latitude":30.25,"longitude":40.25}]})" : "{}";
      s->write("HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: " + QByteArray::number(body.size()) + "\r\n\r\n" + body);
      s->disconnectFromHost();
    });
  });
  NetFactory net;
  net.port = server.serverPort();
  QQuickView v;
  view = &v;
  v.engine()->setNetworkAccessManagerFactory(&net);
  v.engine()->addImportPath(argv[2]);
  v.setSource(QUrl::fromLocalFile(argv[1]));
  if (!v.rootObject()) return 2;
  v.show();
  if (!QTest::qWaitForWindowExposed(&v)) return 2;

  // The weather widget: Old Town deleted, Example Town typed, Save tapped.
  open("settings", "weather", OLD_TOWN);
  QQuickItem *f = field("Old Town");
  if (!f) qFatal("no place field");
  erase(f);
  compose(f, "Example Town");
  check("a composing word is shown but is not the field's text",
        f->property("text").toString().isEmpty() && f->property("displayText").toString() == "Example Town", f->property("text").toString());
  tap("Save");
  waitSaved();
  check("the place being composed is looked up", asked == "Example Town", asked);
  check("the place being composed is saved", savedValue("place").toString() == "Example Town" && savedValue("latitude").toDouble() == 30.25, saved());

  // Typed in the middle of the text, and over selected text.
  open("settings", "weather", OLD_TOWN);
  f = field("Old Town");
  erase(f);
  commit(f, "New City");
  f->setProperty("cursorPosition", 4);
  compose(f, "York ");
  tap("Save");
  waitSaved();
  check("a composing word goes where the cursor is", asked == "New York City", asked);
  open("settings", "weather", OLD_TOWN);
  f = field("Old Town");
  f->forceActiveFocus();
  QMetaObject::invokeMethod(f, "selectAll");
  compose(f, "Example Town");
  tap("Save");
  waitSaved();
  check("a composing word replaces the selected text", asked == "Example Town", asked);
  open("settings", "notes", R"({"text":"New City"})");
  f = field("New City");
  f->forceActiveFocus();
  f->setProperty("cursorPosition", 4);
  compose(f, "York ");
  tap("Save");
  check("the same in a note", savedValue("text").toString() == "New York City", saved());

  // Not found: the sheet stays, the word is still being composed, once.
  placeKnown = false;
  open("settings", "weather", OLD_TOWN);
  QPointer<QQuickItem> kept = field("Old Town");
  erase(kept);
  compose(kept, "Example Town");
  tap("Save");
  QTest::qWait(300);
  check("a place that isn't found leaves the field as it was",
        saved().isEmpty() && kept && kept->property("displayText").toString() == "Example Town" && kept->property("preeditText").toString() == "Example Town",
        saved());
  placeKnown = true;

  // As before: a cleared place with the location on is saved as no place.
  open("settings", "weather", OLD_TOWN);
  erase(field("Old Town"));
  tap("Save");
  check("a cleared place is saved as none, without a lookup",
        asked.isEmpty() && savedValue("place") == QJsonValue("") && savedValue("latitude").isNull(), saved());

  // Every other field that Save takes, and two at once: the first keeps its
  // word when the second gets the focus.
  const struct { const char *type, *key; } fields[] = {
    {"clock", "timeFormat"}, {"clock", "dateFormat"}, {"notes", "text"}, {"command", "title"},
    {"command", "text"}, {"command", "command"}, {"command", "interval"}, {"command", "tap"}, {"user:demo", "city"}};
  for (const auto &c : fields) {
    const bool number = !strcmp(c.key, "interval");
    open("settings", c.type, qPrintable(QString(R"({"%1":"111"})").arg(c.key)));
    f = field("111");
    if (!f) qFatal("no field %s", c.key);
    erase(f);
    compose(f, number ? "60" : "word");
    tap("Save");
    const QJsonValue got = savedValue(c.key);
    check(qPrintable(QString("%1: %2").arg(c.type, c.key)), number ? got.toInt() == 60 : got.toString() == "word", saved());
  }
  open("settings", "command", R"({"title":"111","text":"222"})");
  QQuickItem *first = field("111"), *second = field("222");
  erase(first);
  compose(first, "one");
  erase(second);
  compose(second, "two");
  tap("Save");
  check("two fields at once", savedValue("title").toString() == "one" && savedValue("text").toString() == "two", saved());

  // Leaving without Save asks about a word still being composed, as about any
  // other edit: the cross, a tap outside, Back.
  const struct { const char *name; void (*leave)(); } ways[] = {
    {"the cross", [] { tap("\U000F0156", "iconText"); }},
    {"a tap outside", [] { QTest::mouseClick(view, Qt::LeftButton, {}, QPoint(10, 10)); }},
    {"Back", [] { QMetaObject::invokeMethod(view->rootObject(), "back"); }}};
  for (const auto &way : ways) {
    const auto left = [] { return home()->property("sheet").toString().isEmpty(); };
    open("settings", "notes", R"({"text":""})");
    f = field("");
    compose(f, "Milk");
    way.leave();
    QTest::qWait(20);
    check(qPrintable(QString("%1 asks about a composing word").arg(way.name)), !left() && shows("Discard changes"), left() ? "closed" : "not asked");
    if (!left()) tap("Save");
    check(qPrintable(QString("%1, then Save, keeps it").arg(way.name)), savedValue("text").toString() == "Milk", saved());
    open("settings", "notes", R"({"text":"Milk"})");
    f = field("Milk");
    erase(f);
    compose(f, "Milk");
    way.leave();
    QTest::qWait(20);
    check(qPrintable(QString("%1 doesn't ask when nothing is changed").arg(way.name)), left(), "still open");
    open("settings", "notes", R"({"text":""})");
    f = field("");
    compose(f, "Milk");
    QInputMethodEvent none;
    QCoreApplication::sendEvent(f, &none);
    way.leave();
    QTest::qWait(20);
    check(qPrintable(QString("%1 doesn't ask about a word taken back").arg(way.name)), left(), "still open");
    // The keyboard drops the word once another field has the focus.
    open("settings", "command", R"({"title":"111","text":"222"})");
    f = field("111");
    compose(f, "one");
    field("222")->forceActiveFocus();
    QCoreApplication::sendEvent(f, &none);
    way.leave();
    QTest::qWait(20);
    check(qPrintable(QString("%1 doesn't ask about a word dropped in a field left behind").arg(way.name)), left(), "still open");
  }

  // What Home.qml asks when the sheet is closed from outside (Home, a turn).
  const auto hasUnsaved = [] {
    QVariant r;
    QMetaObject::invokeMethod(view->rootObject(), "hasUnsaved", Q_RETURN_ARG(QVariant, r));
    return r.toBool();
  };
  open("settings", "command", R"({"title":"111","text":"222"})");
  f = field("111");
  compose(f, "one");
  check("going Home finds a composing word unsaved", hasUnsaved(), "nothing unsaved");
  field("222")->forceActiveFocus();
  QInputMethodEvent gone;
  QCoreApplication::sendEvent(f, &gone);
  check("going Home doesn't ask about a word dropped in a field left behind", !hasUnsaved(), "unsaved");

  commit(field("222"), "two");
  const bool before = hasUnsaved();
  home()->setProperty("sheet", "");
  check("nothing is unsaved once the sheet is closed", before && !hasUnsaved(), before ? "unsaved" : "the edit was not taken");

  // Another widget's settings opened over these: the word isn't taken along.
  open("settings", "notes", R"({"text":""})");
  compose(field(""), "Milk");
  QMetaObject::invokeMethod(view->rootObject(), "showSettings", Q_ARG(QVariant, "w2"));
  QTest::qWait(50);
  f = field("");
  if (!f) qFatal("no field for the other widget");
  check("another widget's settings start without the word composed before",
        f->property("displayText").toString().isEmpty() && !hasUnsaved(), f->property("displayText").toString());
  compose(f, "Eggs");
  tap("Save");
  check("and save their own word", savedValue("text").toString() == "Eggs", saved());

  // A settings sheet destroyed late, after another was opened, leaves that
  // one's count alone. The Loader destroys the old one first, so the test
  // makes the late one itself.
  open("settings", "command", R"({"title":"111","text":"222"})");
  QMetaObject::invokeMethod(view->rootObject(), "makeSpare");
  open("settings", "command", R"({"title":"111","text":"222"})");
  QMetaObject::invokeMethod(view->rootObject(), "destroySpare");
  QTest::qWait(50);
  if (!view->rootObject()->property("spareGone").toBool()) qFatal("the spare sheet was not made and destroyed");
  f = field("111");
  compose(f, "one");
  field("222")->forceActiveFocus();
  QInputMethodEvent dropped;
  QCoreApplication::sendEvent(f, &dropped);
  QMetaObject::invokeMethod(view->rootObject(), "back");
  QTest::qWait(20);
  check("a settings sheet destroyed late leaves the open one's count alone", home()->property("sheet").toString().isEmpty(), "still open");

  // The same with an edit that is kept: it stays unsaved, and Back asks.
  open("settings", "command", R"({"title":"111","text":"222"})");
  QMetaObject::invokeMethod(view->rootObject(), "makeSpare");
  open("settings", "command", R"({"title":"111","text":"222"})");
  commit(field("111"), "one");
  if (!view->rootObject()->property("unsaved").toBool()) qFatal("the edit was not taken");
  QMetaObject::invokeMethod(view->rootObject(), "destroySpare");
  QTest::qWait(50);
  if (!view->rootObject()->property("spareGone").toBool()) qFatal("the spare sheet was not made and destroyed");
  check("a settings sheet destroyed late leaves the open one's edit unsaved", view->rootObject()->property("unsaved").toBool(), "counted as saved");
  QMetaObject::invokeMethod(view->rootObject(), "back");
  QTest::qWait(20);
  check("Back still asks about that edit", home()->property("sheet").toString() == "settings" && shows("Discard changes"), "not asked");

  open("create", "clock", "{}");
  f = field("");
  compose(f, "Tides");
  tap("Create");
  check("the widget being described", home()->property("created").toString() == "Tides", home()->property("created").toString());
  return failed ? 1 : 0;
}
