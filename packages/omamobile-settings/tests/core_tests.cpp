// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Marsel Nenaj
#include "backend.h"
#include "deviceinfocontroller.h"
#include <QQuickItem>
#include <QQuickWindow>
#include <functional>
#include "actionrunner.h"
#include "appiconprovider.h"
#include "home_guard.h"
#include <QtTest>
#include <QQmlComponent>
#include <memory>
#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QSaveFile>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QTemporaryDir>

class CoreTests : public QObject {
    Q_OBJECT
private slots:
    void initTestCase() {
        QCoreApplication::setApplicationVersion("0.1.0");
        QVERIFY(m_stubs.isValid());
        const QMap<QString, QByteArray> answers{{"on", R"({"available":true,"limit":90})"}, {"off", R"({"available":false})"}};
        for (auto it = answers.begin(); it != answers.end(); ++it) {
            QVERIFY(QDir(m_stubs.path()).mkpath(it.key()));
            QFile f(stubs(it.key()) + "/charge.sh");
            QVERIFY(f.open(QIODevice::WriteOnly));
            f.write("printf '%s\\n' '" + it.value() + "'\n");
            QFile apps(stubs(it.key()) + "/apps.sh");
            QVERIFY(apps.open(QIODevice::WriteOnly));
            apps.write("case $1 in\n"
                       "  list) printf '%s\\n' '{\"apps\":[{\"id\":\"org.a.B\",\"name\":\"B\",\"icon\":\"b\"},{\"id\":\"c\",\"name\":\"C\",\"icon\":\"/c.png\"}],\"at\":1}' ;;\n"
                       "  cached) printf '%s\\n' '{\"apps\":null}' ;;\n"
                       "  info) printf '{\"id\":\"%s\",\"name\":\"B\",\"icon\":\"b\",\"path\":\"/x\",\"package\":\"bpkg\",\"version\":\"1-1\",\"size\":\"1.0 MiB\"}\\n' \"$2\" ;;\n"
                       "  *) printf '{\"args\":\"%s\"}\\n' \"$*\" ;;\n"
                       "esac\n");
            QFile a(stubs(it.key()) + "/accessibility.sh");
            QVERIFY(a.open(QIODevice::WriteOnly));
            a.write(it.key() == "on"
                ? "printf '%s\\n' '{\"text\":{\"available\":true,\"size\":14,\"sizes\":[12,14,16,18]},\"animations\":{\"available\":true,\"on\":false}}'\n"
                : "printf '%s\\n' '{\"text\":{\"available\":false},\"animations\":{\"available\":false}}'\n");
        }
        // "all": every section of the Accessibility page
        QVERIFY(QDir(m_stubs.path()).mkpath("all"));
        QFile all(stubs("all") + "/accessibility.sh");
        QVERIFY(all.open(QIODevice::WriteOnly));
        all.write("printf '%s\\n' '{\"text\":{\"available\":true,\"size\":14,\"sizes\":[12,14,16,18]},\"animations\":{\"available\":true,\"on\":false},\"longpress\":{\"available\":true,\"on\":true}}'\n");
        // a phone whose Bluetooth service crashed; `start` brings it back, except in "off", where it fails again
        for (const char *dir : {"on", "off"}) {
            QFile v(stubs(dir) + "/services.sh");
            QVERIFY(v.open(QIODevice::WriteOnly));
            const QByteArray down = R"({"id":"network","state":"ok","restarts":0,"fix":""},{"id":"bluetooth","state":"failed","restarts":0,"fix":"start"})";
            const QByteArray up = R"({"id":"network","state":"ok","restarts":0,"fix":""},{"id":"bluetooth","state":"ok","restarts":0,"fix":""})";
            v.write("case $1 in start) printf '%s\\n' '{\"services\":[" + (dir == QByteArray("on") ? up + "]}" : down + "],\"error\":\"it did not start\"}")
                    + "' ;; *) printf '%s\\n' '{\"services\":[" + down + "]}' ;; esac\n");
        }
        // "list" and "find" answer with a page of zones, every other verb with the clock
        for (const char *dir : {"on", "off"}) {
            QFile d(stubs(dir) + "/datetime.sh");
            QVERIFY(d.open(QIODevice::WriteOnly));
            d.write("case $1 in list | find) printf '%s\\n' '{\"zones\":[{\"i\":2,\"name\":\"Europe/Athens\",\"c\":\"1234\"}],\"total\":1,\"more\":false}' ;; *) printf '%s\\n' '"
                    + QByteArray(dir == QByteArray("on") ? R"({"available":true,"ntp":true,"canNtp":true,"synced":true,"timezone":"Europe/Athens","time":"2026-11-21 14:03","offset":"+0200"})"
                                                         : R"({"available":false})") + "' ;; esac\n");
        }
        // "rec": a charger that starts with no limit, takes every set, and logs each call's arguments
        QVERIFY(QDir(m_stubs.path()).mkpath("rec"));
        QFile rec(stubs("rec") + "/charge.sh");
        QVERIFY(rec.open(QIODevice::WriteOnly));
        rec.write("printf '%s\\n' \"$*\" >> \"$(dirname \"$0\")/calls\"\n"
                  "case $1 in set) printf '{\"available\":true,\"limit\":%s}\\n' \"$3\" ;;\n"
                  "*) printf '{\"available\":true,\"limit\":100}\\n' ;; esac\n");
    }
    void probeShowsTheBatteryRowOnlyWhenTheBackendSaysAvailable() {
        Backend on;
        on.setBackendDir(stubs("on"));
        QCOMPARE(on.rows().size(), 6);
        QTRY_COMPARE(on.rows().size(), 7);
        Backend off;
        off.setBackendDir(stubs("off"));
        off.setToolAvailable("charge", true);
        QTRY_COMPARE(off.rows().size(), 6); // the probe's answer clears it
    }
    void navigationRejectsUnknownAndHiddenActions() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QVERIFY(backend.catalogProblems().isEmpty());
        QCOMPARE(backend.rows().size(), 6); // the Battery row waits for the charge backend, absent here
        backend.setToolAvailable("charge", true);
        QCOMPARE(backend.rows().size(), 7);
        backend.setToolAvailable("charge", false);
        QCOMPARE(backend.rows().size(), 6);
        QVERIFY(!backend.navigate("recording"));
        backend.activate("arbitrary-command");
        QCOMPARE(backend.page(), QString("root"));
        backend.activate("about");
        QCOMPARE(backend.page(), QString("about"));
        backend.activate("about");
        QCOMPARE(backend.page(), QString("about"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
    }
    void displayPageGoesBackToRoot() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QVERIFY(backend.navigate("display"));
        QCOMPARE(backend.page(), QString("display"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
    }
    void batteryPageGoesBackToRoot() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QVERIFY(backend.navigate("battery"));
        QCOMPARE(backend.page(), QString("battery"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
        backend.search("charge limit");
        QCOMPARE(backend.rows().size(), 0); // hidden from search too while the backend reports no limit
        backend.setToolAvailable("charge", true);
        backend.search("charge limit");
        QCOMPARE(backend.rows().size(), 1);
        QCOMPARE(backend.rows().first().toMap()["id"].toString(), QString("battery"));
    }
    void appsPageGoesBackToRoot() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QVERIFY(backend.navigate("apps"));
        QCOMPARE(backend.page(), QString("apps"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
        backend.search("Installed apps");
        QCOMPARE(backend.rows().size(), 1);
        QCOMPARE(backend.rows().first().toMap()["id"].toString(), QString("apps"));
    }
    void runnerTakesAppIdsOnlyForApps() {
        ActionRunner runner;
        runner.setBackendDir(stubs("on"));
        QSignalSpy done(&runner, &ActionRunner::finished);
        const int ok = runner.run("apps", {"open", "org.a.B"});
        QStringList bad;
        for (const auto &id : {QString("../x"), QString("-x"), QString(".x"), QString("a/b"), QString("a..b"), QString("a b"), QString(129, QChar('a'))})
            bad << QString::number(runner.run("apps", {"open", id}));
        bad << QString::number(runner.run("apps", {"Org.a.B", "x"}));      // the verb stays a plain word
        bad << QString::number(runner.run("display", {"set", "org.a.B"})); // other tools keep the plain word
        const int tooMany = runner.run("apps", {"open", "a", "b"});
        QTRY_COMPARE(done.count(), bad.size() + 2);
        for (const auto &call : done) {
            const int id = call.at(2).toInt();
            if (id == ok) QCOMPARE(call.at(1).toMap().value("args").toString(), QString("open org.a.B"));
            else if (id == tooMany) QCOMPARE(call.at(1).toMap().value("error").toString(), QString("unknown action"));
            else { QVERIFY(bad.contains(QString::number(id))); QCOMPARE(call.at(1).toMap().value("error").toString(), QString("bad argument")); }
        }
    }
    void appsPageListsAndShowsOneApp() {
        ActionRunner runner;
        runner.setBackendDir(stubs("on"));
        Backend backend; // outlives the engine: the style singleton reads it until the engine goes
        backend.setBackendDir(stubs("off"));
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        engine.addImageProvider(QStringLiteral("appicon"), new AppIconProvider);
        QQmlComponent component(&engine, QUrl("qrc:/AppsPage.qml"));
        std::unique_ptr<QObject> page(component.create());
        QVERIFY2(page, qPrintable(component.errorString()));
        // the page runs `apps cached` and `apps list` through the runner (the stub, not an installed backend)
        QTRY_VERIFY(!page->property("scanning").toBool());
        QVERIFY2(page->property("apps").toList().size() == 2, qPrintable(page->property("status").toString()));
        QCOMPARE(page->property("status").toString(), QString());
        QVERIFY(!page->property("canGoBack").toBool());
        QVariant icon;
        QMetaObject::invokeMethod(page.get(), "iconSource", Q_RETURN_ARG(QVariant, icon), Q_ARG(QVariant, QString("/opt/a b/x#1?.png")));
        QCOMPARE(icon.toString(), QString("file:///opt/a%20b/x%231%3F.png"));
        QMetaObject::invokeMethod(page.get(), "iconSource", Q_RETURN_ARG(QVariant, icon), Q_ARG(QVariant, QString("we#ird?n")));
        QCOMPARE(icon.toString(), QString("image://appicon/we%23ird%3Fn"));
        AppIconProvider provider;   // decodes the name: a theme lookup of "we#ird?n" (missing, so the fallback), never empty
        QSize got;
        QVERIFY(!provider.requestPixmap("we%23ird%3Fn", &got, QSize(24, 24)).isNull());
        QMetaObject::invokeMethod(page.get(), "showApp", Q_ARG(QVariant, page->property("apps").toList().at(0)));
        QVERIFY(page->property("canGoBack").toBool());
        QTRY_COMPARE(page->property("info").toMap().value("package").toString(), QString("bpkg"));
        QCOMPARE(page->property("info").toMap().value("id").toString(), QString("org.a.B"));
        QMetaObject::invokeMethod(page.get(), "goBack");
        QVERIFY(!page->property("canGoBack").toBool());
        // an ID the runner refuses is shown but not asked about, and a late answer for the app before it is dropped
        QMetaObject::invokeMethod(page.get(), "showApp", Q_ARG(QVariant, page->property("apps").toList().at(0)));
        const int late = page->property("infoReq").toInt();
        QVERIFY(late > 0);
        const QVariant odd = QVariantMap{{"id", "My App"}, {"name", "My App"}, {"icon", ""}, {"open", false}};
        QMetaObject::invokeMethod(page.get(), "showApp", Q_ARG(QVariant, odd));
        QVERIFY(!page->property("infoBusy").toBool());
        QVERIFY(page->property("infoStatus").toString().contains("Open it from the app drawer"));
        QCOMPARE(page->property("infoReq").toInt(), -1);
        QTest::qWait(300);   // the earlier info answer arrives now
        QCOMPARE(page->property("info").toMap().value("package").toString(), QString());
        QVERIFY(page->property("infoStatus").toString().contains("Open it from the app drawer"));
    }
    void backLeavesAnAppsDetailFirst() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        backend.setHomeCommand({});
        DeviceInfoController info(true);
        ActionRunner runner;
        runner.setBackendDir(stubs("on"));
        QQmlApplicationEngine engine;
        engine.addImageProvider(QStringLiteral("appicon"), new AppIconProvider);
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("deviceInfo", &info);
        engine.rootContext()->setContextProperty("actions", &runner);
        engine.load(QUrl("qrc:/Main.qml"));
        QCOMPARE(engine.rootObjects().size(), 1);
        auto *window = engine.rootObjects().first();
        QVERIFY(backend.navigate("apps"));
        QObject *page = nullptr;
        QTRY_VERIFY((page = window->findChild<QObject *>("appsPage")) != nullptr);
        QTRY_COMPARE(page->property("apps").toList().size(), 2);
        QMetaObject::invokeMethod(page, "showApp", Q_ARG(QVariant, page->property("apps").toList().at(0)));
        QVERIFY(page->property("canGoBack").toBool());
        QVERIFY(QMetaObject::invokeMethod(window, "goBack"));   // the detail goes back to the list
        QCOMPARE(backend.page(), QString("apps"));
        QVERIFY(!page->property("canGoBack").toBool());
        QVERIFY(QMetaObject::invokeMethod(window, "goBack"));   // the list goes back to the root
        QCOMPARE(backend.page(), QString("root"));
    }
    void accessibilityPageGoesBackToRoot() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QVERIFY(backend.navigate("accessibility"));
        QCOMPARE(backend.page(), QString("accessibility"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
        backend.search("Accessibility");
        QCOMPARE(backend.rows().size(), 1);
        QCOMPARE(backend.rows().first().toMap()["id"].toString(), QString("accessibility"));
    }
    void accessibilityPageShowsTheBackendAnswer_data() {
        QTest::addColumn<QString>("stub");
        QTest::newRow("available") << "on";
        QTest::newRow("not available") << "off";
    }
    void accessibilityPageShowsTheBackendAnswer() {
        QFETCH(QString, stub);
        ActionRunner runner;
        runner.setBackendDir(stubs(stub));
        Backend backend; // outlives the engine: the style singleton reads it until the engine goes
        backend.setBackendDir(stubs(stub));
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        QQmlComponent component(&engine, QUrl("qrc:/AccessibilityPage.qml"));
        std::unique_ptr<QObject> page(component.create());
        QVERIFY2(page, qPrintable(component.errorString()));
        // the page runs `accessibility get` through the runner (the stub, not an installed backend) and shows its answer
        QTRY_VERIFY(!page->property("busy").toBool());
        QCOMPARE(page->property("textAvailable").toBool(), stub == "on");
        QCOMPARE(page->property("animAvailable").toBool(), stub == "on");
        if (stub == "on") {
            QCOMPARE(page->property("textSize").toInt(), 14);
            QCOMPARE(page->property("anim").toString(), QString("off"));
        }
    }
    void accessibilityPageScrollsToItsLastButtons() {
        ActionRunner runner;
        runner.setBackendDir(stubs("all"));
        Backend backend; // outlives the engine: the style singleton reads it until the engine goes
        backend.setBackendDir(stubs("all"));
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        QQmlComponent component(&engine, QUrl("qrc:/AccessibilityPage.qml"));
        QQuickWindow window;
        window.resize(900, 236); // about what a phone in landscape leaves for a page
        std::unique_ptr<QObject> object(component.create());
        auto *page = qobject_cast<QQuickItem *>(object.get());
        QVERIFY2(page, qPrintable(component.errorString()));
        page->setParentItem(window.contentItem());
        page->setSize(window.size());
        window.show();
        QTRY_VERIFY(page->property("lpAvailable").toBool());
        // the lower edge of the lowest button, in the page's coordinates
        std::function<qreal(QQuickItem *)> lowest = [&](QQuickItem *at) {
            qreal edge = at->isVisible() && at->property("visualState").isValid() ? at->mapRectToItem(page, at->boundingRect()).bottom() : 0;
            for (auto *child : at->childItems())
                edge = qMax(edge, lowest(child));
            return edge;
        };
        QTRY_VERIFY(lowest(page) > page->height()); // too high for the screen, or this shows nothing
        auto *flick = page->property("contentItem").value<QQuickItem *>();
        QVERIFY2(flick, "the page has nothing that scrolls");
        QTRY_VERIFY(flick->property("contentHeight").toReal() > page->height());
        flick->setProperty("contentY", flick->property("contentHeight").toReal() - page->height());
        QTRY_VERIFY(lowest(page) <= page->height());
        QCOMPARE(flick->property("contentWidth").toReal(), page->property("availableWidth").toReal());
        // a change that fails says so at the top: the page goes there; a failed refresh doesn't move it
        const auto answer = [&](bool set) {
            page->setProperty("setting", set);
            QMetaObject::invokeMethod(page, "apply", Q_ARG(QVariant, QVariant(QVariantMap{{"error", "no"}})));
            return flick->property("contentY").toReal();
        };
        QVERIFY(answer(false) > 0);
        QCOMPARE(answer(true), 0.0);
    }
    void servicesPageStartsACrashedService_data() {
        QTest::addColumn<QString>("stub");
        QTest::newRow("comes back") << "on";
        QTest::newRow("fails again") << "off";
    }
    void servicesPageStartsACrashedService() {
        QFETCH(QString, stub);
        ActionRunner runner;
        runner.setBackendDir(stubs(stub));
        Backend backend; // outlives the engine: the style singleton reads it until the engine goes
        backend.setBackendDir(stubs(stub));
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        QQmlComponent component(&engine, QUrl("qrc:/ServicesPage.qml"));
        std::unique_ptr<QObject> page(component.create());
        QVERIFY2(page, qPrintable(component.errorString()));
        QTRY_VERIFY(!page->property("busy").toBool());
        QCOMPARE(page->property("status").toString(), QString("Needs attention: Bluetooth"));
        QVERIFY(QMetaObject::invokeMethod(page.get(), "start", Q_ARG(QVariant, QString("bluetooth"))));
        QCOMPARE(page->property("starting").toString(), QString("bluetooth"));
        QTRY_COMPARE(page->property("starting").toString(), QString());
        const QString after = stub == "on" ? "Everything that is on is running." : "Bluetooth: it did not start.";
        QCOMPARE(page->property("status").toString(), after);
        // a refresh keeps the error of a failed start on screen
        QVERIFY(QMetaObject::invokeMethod(page.get(), "refresh"));
        QTRY_VERIFY(!page->property("busy").toBool());
        QCOMPARE(page->property("status").toString(), stub == "on" ? QString("Needs attention: Bluetooth") : after);
    }
    void dateTimePageIsFoundBySearchAndGoesBack() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        backend.search("time zone");
        QCOMPARE(backend.rows().size(), 1);
        backend.activate("datetime");
        QCOMPARE(backend.page(), QString("datetime"));
        QCOMPARE(backend.title(), QString("Date & time"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
    }
    void dateTimePageShowsTheBackendAnswer_data() {
        QTest::addColumn<QString>("stub");
        QTest::newRow("available") << "on";
        QTest::newRow("not available") << "off";
    }
    void dateTimePageShowsTheBackendAnswer() {
        QFETCH(QString, stub);
        ActionRunner runner;
        runner.setBackendDir(stubs(stub));
        Backend backend;
        backend.setBackendDir(stubs(stub));
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        QQmlComponent component(&engine, QUrl("qrc:/DateTimePage.qml"));
        std::unique_ptr<QObject> page(component.create());
        QVERIFY2(page, qPrintable(component.errorString()));
        // the page sends two requests (the clock and the zone list); wait for both answers
        if (stub == "on") QTRY_VERIFY(page->property("available").toBool() && page->property("zones").toList().size() == 1);
        else QTRY_VERIFY(page->property("status").toString().startsWith("This phone's clock settings"));
        QVERIFY(!page->property("busy").toBool());
        if (stub == "on") {
            QVERIFY(page->property("ntp").toBool());
            QCOMPARE(page->property("timezone").toString(), QString("Europe/Athens"));
            QCOMPARE(page->property("clock").toString(), QString("2026-11-21 14:03"));
            QCOMPARE(page->property("zones").toList().size(), 1); // the list is read on open
            QCOMPARE(page->property("zones").toList().first().toMap().value("name").toString(), QString("Europe/Athens"));
        } else {
            QVERIFY(!page->property("available").toBool());
        }
        QVariant wordResult;
        // "Show more" appends: the model is not reset, so the list keeps its place
        if (stub == "on") {
            auto *model = page->findChild<QObject *>("zoneModel");
            QVERIFY(model);
            QSignalSpy reset(model, SIGNAL(modelReset()));
            QSignalSpy inserted(model, SIGNAL(rowsInserted(QModelIndex, int, int)));
            const int gen = page->property("zonesGen").toInt();
            QMetaObject::invokeMethod(page.get(), "apply",
                QVariant(QVariantMap{{"zones", QVariantList{QVariantMap{{"i", 3}, {"name", "Europe/Berlin"}, {"c", 5}}}}, {"more", false}, {"total", 2}}),
                QVariant(QString("zones%1:1").arg(gen)));
            QCOMPARE(reset.count(), 0);
            QCOMPARE(inserted.count(), 1);
            QCOMPARE(model->property("count").toInt(), 2);
        }
        // a read that ends while a set waits for the password is dropped; the set's own answer is used
        QMetaObject::invokeMethod(page.get(), "request", QVariant(QString("set")), QVariant(QStringList{"ntp", "on"}));
        page->setProperty("kinds", QVariantMap()); // the stub would answer this call too; the test applies the answers itself
        QCOMPARE(page->property("setsPending").toInt(), 1);
        QVERIFY(page->property("busy").toBool());
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"available", true}, {"timezone", "Asia/Tokyo"}}), QVariant(QString("get0")));
        QVERIFY(page->property("timezone").toString() != "Asia/Tokyo");
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"available", true}, {"timezone", "Asia/Tokyo"}}), QVariant(QString("set")));
        QCOMPARE(page->property("setsPending").toInt(), 0);
        QCOMPARE(page->property("timezone").toString(), QString("Asia/Tokyo"));
        QTRY_VERIFY(!page->property("busy").toBool());
        // a search dropped while a set waits runs again after the set's answer, also when that answer is an error
        QMetaObject::invokeMethod(page.get(), "request", QVariant(QString("set")), QVariant(QStringList{"ntp", "off"}));
        page->setProperty("kinds", QVariantMap());
        const int genBefore = page->property("zonesGen").toInt();
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"zones", QVariantList{}}, {"total", 0}}),
                                  QVariant(QString("zones%1:0").arg(genBefore)));
        QVERIFY(page->property("needSearch").toBool());
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"error", "could not change automatic time"}}), QVariant(QString("set")));
        QVERIFY(!page->property("needSearch").toBool());
        QCOMPARE(page->property("zonesGen").toInt(), genBefore + 1);
        QCOMPARE(page->property("setStatus").toString(), QString("could not change automatic time"));
        // the replayed search's answer must not erase that line
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"zones", QVariantList{}}, {"total", 0}}),
                                  QVariant(QString("zones%1:0").arg(genBefore + 1)));
        QCOMPARE(page->property("setStatus").toString(), QString("could not change automatic time"));
        QCOMPARE(page->property("listStatus").toString(), QString("No time zone matches."));
        QTRY_VERIFY(!page->property("busy").toBool());
        // a clock read sent before the set (generation 0) that ends after it must not overwrite the set's result
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"available", true}, {"timezone", "UTC"}}), QVariant(QString("get0")));
        QCOMPARE(page->property("timezone").toString(), QString("Asia/Tokyo"));
        // a failed read later keeps the page and the last values, with an error line
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"available", false}}), QVariant(QString("get2")));
        QVERIFY(page->property("available").toBool());
        QCOMPARE(page->property("timezone").toString(), QString("Asia/Tokyo"));
        QVERIFY(page->property("status").toString().contains("last values"));
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"error", "x"}}), QVariant(QString("get2")));
        QVERIFY(page->property("available").toBool());
        // the query is folded to ASCII lowercase letters and digits, in words of at most 16
        for (const auto &c : QList<QPair<QString, QString>>{{QString::fromUtf8("São"), "sao"}, {QString::fromUtf8("Zürich"), "zurich"},
                                                           {QString::fromUtf8("Ålesund Ø ß"), "alesundoss"}, {"New York", "newyork"}}) {
            QVariant w;
            QMetaObject::invokeMethod(page.get(), "word", Q_RETURN_ARG(QVariant, w), QVariant(c.first));
            QCOMPARE(w.toString(), c.second);
        }
        QVariant parts;
        QMetaObject::invokeMethod(page.get(), "words", Q_RETURN_ARG(QVariant, parts), QVariant(QString(40, 'a') + " b"));
        QCOMPARE(parts.toStringList(), (QStringList{QString(16, 'a'), QString(16, 'a'), QString(8, 'a') + "b"}));
        QMetaObject::invokeMethod(page.get(), "words", Q_RETURN_ARG(QVariant, parts), QVariant(QString(100, 'a')));
        QCOMPARE(parts.toStringList().size(), 4);   // cut at 64 characters
        // non-Latin text strips to nothing, so the search falls back to the full list
        QMetaObject::invokeMethod(page.get(), "word", Q_RETURN_ARG(QVariant, wordResult), QVariant(QString::fromUtf8("Αθήνα")));
        QCOMPARE(wordResult.toString(), QString());
        // a backend error is shown, and the page stays usable
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"error", "could not change the time zone"}}), QVariant(QString("set")));
        QCOMPARE(page->property("setStatus").toString(), QString("could not change the time zone"));
        QVERIFY(!page->property("busy").toBool());
    }
    void dateTimePageStaysUsableDuringARead() {
        ActionRunner runner;
        runner.setBackendDir(stubs("on"));
        Backend backend;
        backend.setBackendDir(stubs("on"));
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        QQmlComponent component(&engine, QUrl("qrc:/DateTimePage.qml"));
        std::unique_ptr<QObject> page(component.create());
        QVERIFY2(page, qPrintable(component.errorString()));
        QTRY_COMPARE(page->property("zones").toList().size(), 1);
        QTRY_VERIFY(!page->property("busy").toBool());
        auto *on = page->findChild<QObject *>("automaticOn");
        QVERIFY(on);
        QVERIFY(on->property("enabled").toBool());
        // the clock's read every 5 s does not take the buttons away; a change that waits for the password does
        QMetaObject::invokeMethod(page.get(), "refresh");
        QVERIFY(page->property("busy").toBool());
        QVERIFY(on->property("enabled").toBool());
        QTRY_VERIFY(!page->property("busy").toBool());
        QMetaObject::invokeMethod(page.get(), "request", QVariant(QString("set")), QVariant(QStringList{"ntp", "on"}));
        QVERIFY(!on->property("enabled").toBool());
        QTRY_VERIFY(on->property("enabled").toBool());
        // "Show more" waits for the running search, so one list never gets another search's rows
        auto *list = page->findChild<QObject *>("zoneList");
        QVERIFY(list);
        auto *more = list->property("footerItem").value<QObject *>();
        QVERIFY(more);
        QVERIFY(more->property("enabled").toBool());
        QMetaObject::invokeMethod(page.get(), "search", QVariant(0));
        QVERIFY(!more->property("enabled").toBool());
        QTRY_VERIFY(more->property("enabled").toBool());
        // what a search said stays when the clock is read again
        auto apply = [&page](const QVariantMap &r, const QString &kind) {
            QMetaObject::invokeMethod(page.get(), "apply", QVariant(r), QVariant(kind));
        };
        const QString gen = QString::number(page->property("zonesGen").toInt());
        apply({{"zones", QVariantList{}}, {"total", 0}}, "zones" + gen + ":0");
        QCOMPARE(page->property("listStatus").toString(), QString("No time zone matches."));
        QMetaObject::invokeMethod(page.get(), "refresh");
        QTRY_VERIFY(!page->property("busy").toBool());
        QCOMPARE(page->property("listStatus").toString(), QString("No time zone matches."));
        // a search that failed offers no "Show more" for the old list, and the next clock read asks again
        page->setProperty("more", true);
        apply({{"error", "cannot read the time zone list"}}, "zones" + gen + ":0");
        QVERIFY(!page->property("more").toBool());
        QCOMPARE(page->property("listStatus").toString(), QString("cannot read the time zone list"));
        QMetaObject::invokeMethod(page.get(), "refresh");
        QTRY_COMPARE(page->property("listStatus").toString(), QString());
        QCOMPARE(page->property("zones").toList().size(), 1);
    }
    void dateTimeSearchMakesRoomAndBackLeavesIt() {
        ActionRunner runner;
        runner.setBackendDir(stubs("on"));
        Backend backend;
        backend.setBackendDir(stubs("on"));
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        QQmlComponent component(&engine, QUrl("qrc:/DateTimePage.qml"));
        QQuickWindow window;
        // a 360x800 phone with the on-screen keyboard up: what Main.qml's header leaves
        window.resize(320, 300);
        window.show();
        std::unique_ptr<QObject> page(component.create());
        QVERIFY2(page, qPrintable(component.errorString()));
        auto *item = qobject_cast<QQuickItem *>(page.get());
        QVERIFY(item);
        item->setParentItem(window.contentItem());
        item->setSize(window.size());
        QTRY_COMPARE(page->property("zones").toList().size(), 1);
        auto *field = page->findChild<QQuickItem *>("zoneField");
        auto *list = page->findChild<QQuickItem *>("zoneList");
        auto *clock = page->findChild<QQuickItem *>("clockLabel");
        QVERIFY(field && list && clock);
        QVERIFY(clock->isVisible());
        QVERIFY(!page->property("canGoBack").toBool());
        // on its side the phone has less room still: the page scrolls to the end of the list
        item->setHeight(236);
        QTRY_VERIFY(page->property("interactive").toBool());
        QVERIFY(list->height() >= 120);
        QVERIFY(list->y() + list->height() <= page->property("contentHeight").toReal() + 0.5);
        // a drag on the list goes on to the page when the list fits or is at its end, and moves only the list elsewhere
        const qreal end = page->property("contentHeight").toReal() - item->height();
        auto *bar = page->findChild<QObject *>("pageBar");
        QVERIFY(bar);
        auto drag = [&](int by) {
            const QPoint from = list->mapToScene(QPointF(list->width() / 2, by > 0 ? 20 : 60)).toPoint();
            QTest::mousePress(&window, Qt::LeftButton, {}, from);
            for (int i = 1; i <= 12; i++) QTest::mouseMove(&window, from + QPoint(0, by * i / 12), 10);
            QCOMPARE(bar->property("opacity").toReal() > 0, page->property("moving").toBool());
            QTest::mouseRelease(&window, Qt::LeftButton, {}, from + QPoint(0, by));
            QTRY_VERIFY(!page->property("moving").toBool() && !list->property("moving").toBool());
        };
        QTRY_COMPARE(bar->property("opacity").toReal(), 0.0);
        page->setProperty("contentY", end);
        drag(60);
        QVERIFY(page->property("contentY").toReal() < end);
        auto *model = page->findChild<QAbstractListModel *>("zoneModel");
        QVERIFY(model);
        for (int i = 1; i < 30; i++)
            QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"zones", QVariantList{QVariantMap{{"i", i}, {"name", QString("Zone/%1").arg(i)}, {"c", "1"}}}}, {"total", 30}}),
                                      QVariant(QString("zones%1:%2").arg(page->property("zonesGen").toInt()).arg(i)));
        QTRY_COMPARE(model->rowCount(), 30);
        QTRY_VERIFY(list->property("contentHeight").toReal() > 1000);   // 30 rows laid out
        page->setProperty("contentY", end);
        drag(60);   // the list is at its top
        QVERIFY(page->property("contentY").toReal() < end);
        QCOMPARE(list->property("contentY").toReal(), 0.0);
        const qreal middle = 600;
        list->setProperty("contentY", middle);
        page->setProperty("contentY", end);
        drag(60);
        QCOMPARE(page->property("contentY").toReal(), end);
        QVERIFY(list->property("contentY").toReal() < middle);
        QMetaObject::invokeMethod(list, "positionViewAtEnd");
        const qreal bottom = list->property("contentY").toReal();
        page->setProperty("contentY", end - 40);
        drag(-60);
        QVERIFY(page->property("contentY").toReal() > end - 40);
        QCOMPARE(list->property("contentY").toReal(), bottom);
        // with the keyboard up as well a search scrolls too: one that starts further down shows its field
        item->setHeight(150);
        page->setProperty("contentY", end);
        field->forceActiveFocus();
        QTRY_VERIFY(!clock->isVisible());
        QVERIFY(page->property("interactive").toBool());
        QTRY_COMPARE(page->property("contentY").toReal(), 0.0);
        QTRY_VERIFY(field->mapToItem(item, QPointF(0, 0)).y() >= 0 && field->mapToItem(item, QPointF(0, field->height())).y() <= item->height());
        QMetaObject::invokeMethod(page.get(), "goBack");
        item->setHeight(window.height());
        field->forceActiveFocus();
        QVERIFY(page->property("canGoBack").toBool());
        QVERIFY(!clock->isVisible());
        QTRY_VERIFY(!page->property("interactive").toBool());
        // the whole list is inside the page, with room for three zones
        QTRY_VERIFY(list->y() + list->height() <= item->height() + 0.5);
        QTRY_VERIFY2(list->height() >= 3 * 48, qPrintable(QString::number(list->height())));
        // a tap on a zone takes the focus: nothing may move under the finger
        list->forceActiveFocus();
        QVERIFY(!clock->isVisible());
        field->setProperty("text", "ath");
        QMetaObject::invokeMethod(page.get(), "goBack");
        QVERIFY(clock->isVisible());
        QCOMPARE(field->property("text").toString(), QString());
        QVERIFY(!page->property("canGoBack").toBool());
        // a zone that was set leaves the search, a refused one doesn't
        field->forceActiveFocus();
        page->setProperty("setsPending", 1);
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"error", "could not change the time zone"}}), QVariant(QString("set")));
        QVERIFY(page->property("searching").toBool());
        page->setProperty("setsPending", 1);
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"available", true}, {"timezone", "Europe/Athens"}}), QVariant(QString("set")));
        QVERIFY(!page->property("searching").toBool());
    }
    void runnerKnowsDatetimeAndRejectsNames() {
        ActionRunner runner;
        runner.setBackendDir(stubs("on"));
        QSignalSpy done(&runner, &ActionRunner::finished);
        const int ok = runner.run("datetime", {"timezone", "2", "1234"});
        const int slash = runner.run("datetime", {"timezone", "Europe/Athens", "1234"});
        QTRY_COMPARE(done.count(), 2);
        for (const auto &call : done) {
            if (call.at(2).toInt() == ok) QCOMPARE(call.at(1).toMap().value("timezone").toString(), QString("Europe/Athens"));
            else QCOMPARE(call.at(1).toMap().value("error").toString(), QString("bad argument"));
        }
        Q_UNUSED(slash);
    }
    void runnerAllowsLongFindOnlyForDatetime() {
        ActionRunner runner;
        runner.setBackendDir(stubs("on"));
        QSignalSpy done(&runner, &ActionRunner::finished);
        const int six = runner.run("datetime", {"find", "0", "aa", "bb", "cc", "dd"});
        const int seven = runner.run("datetime", {"find", "0", "aa", "bb", "cc", "dd", "ee"});
        const int charge = runner.run("charge", {"a", "b", "c", "d"});
        QTRY_COMPARE(done.count(), 3);
        for (const auto &call : done) {
            const int id = call.at(2).toInt();
            if (id == six) QCOMPARE(call.at(1).toMap().value("error").toString(), QString());
            else if (id == seven || id == charge) QCOMPARE(call.at(1).toMap().value("error").toString(), QString("unknown action"));
        }
    }
    void runnerKnowsChargeAndRejectsOthers() {
        ActionRunner runner;
        runner.setBackendDir(stubs("off"));
        QSignalSpy done(&runner, &ActionRunner::finished);
        const int bad = runner.run("nope", {"get"});
        const int badArg = runner.run("charge", {"set", "limit", "80;x"});
        const int charge = runner.run("charge", {"get"});
        QTRY_COMPARE(done.count(), 3);
        QMap<int, QString> errors;
        QMap<int, QVariantMap> answers;
        for (const auto &call : done) {
            errors[call.at(2).toInt()] = call.at(1).toMap()["error"].toString();
            answers[call.at(2).toInt()] = call.at(1).toMap();
        }
        QCOMPARE(errors[bad], QString("unknown action"));
        QCOMPARE(errors[badArg], QString("bad argument"));
        // the stub's own answer, so the runner ran the stub and not an installed charge.sh
        QCOMPARE(errors[charge], QString());
        QCOMPARE(answers[charge].value("available"), QVariant(false));
    }
    void batteryPageLoadsAndShowsTheBackendAnswer_data() {
        QTest::addColumn<QString>("stub");
        QTest::newRow("available") << "on";
        QTest::newRow("not available") << "off";
    }
    void batteryPageLoadsAndShowsTheBackendAnswer() {
        QFETCH(QString, stub);
        ActionRunner runner;
        runner.setBackendDir(stubs(stub));
        Backend backend; // outlives the engine: the style singleton reads it until the engine goes
        backend.setBackendDir(stubs(stub));
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        QQmlComponent component(&engine, QUrl("qrc:/BatteryPage.qml"));
        std::unique_ptr<QObject> page(component.create());
        QVERIFY2(page, qPrintable(component.errorString()));
        QCOMPARE(page->property("minimum").toInt(), 50);
        QCOMPARE(page->property("maximum").toInt(), 100);
        QCOMPARE(page->property("step").toInt(), 5);
        // the page runs `charge get` through the runner and leaves "busy" with the stub's answer
        QTRY_VERIFY(!page->property("busy").toBool());
        if (stub == "on") {
            QVERIFY(page->property("available").toBool());
            QCOMPARE(page->property("limit").toInt(), 90);
            QVERIFY(page->property("limiting").toBool());
            QCOMPARE(page->property("chosen").toInt(), 90);
            QCOMPARE(page->property("status").toString(), QString("Charging stops at 90\u00a0% and starts again at 85\u00a0%."));
        } else {
            QVERIFY(!page->property("available").toBool());
            QCOMPARE(page->property("status").toString(), QString("Settings cannot set a charge limit on this phone."));
        }
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"available", true}, {"limit", 85}}));
        QVERIFY(page->property("available").toBool());
        QCOMPARE(page->property("limit").toInt(), 85);
        QCOMPARE(page->property("chosen").toInt(), 85);
        QCOMPARE(page->property("status").toString(), QString("Charging stops at 85\u00a0% and starts again at 80\u00a0%."));
        // 100 is no limit: the switch reads off, and the slider keeps the last limit
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"available", true}, {"limit", 100}}));
        QVERIFY(!page->property("limiting").toBool());
        QCOMPARE(page->property("chosen").toInt(), 85);
        QCOMPARE(page->property("status").toString(), QString("Off: the battery charges to 100\u00a0%."));
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"available", false}}));
        QCOMPARE(page->property("status").toString(), QString("Settings cannot set a charge limit on this phone."));
    }
    void batteryPageSwitchAndSliderSendTheLimit() {
        ActionRunner runner;
        runner.setBackendDir(stubs("rec"));
        Backend backend; // its own probe runs `charge get` too: give it the "off" stub, so only the page's calls are logged
        backend.setBackendDir(stubs("off"));
        QFile::remove(stubs("rec") + "/calls");
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        QQmlComponent component(&engine, QUrl("qrc:/BatteryPage.qml"));
        std::unique_ptr<QObject> page(component.create());
        QVERIFY2(page, qPrintable(component.errorString()));
        QTRY_VERIFY(!page->property("busy").toBool());
        auto *toggle = page->findChild<QObject *>("chargeLimitSwitch");
        auto *slider = page->findChild<QObject *>("chargeLimitSlider");
        QVERIFY(toggle && slider);
        // no limit yet: the switch is off, the slider waits at 80 and can't be moved
        QCOMPARE(page->property("limit").toInt(), 100);
        QVERIFY(!toggle->property("checked").toBool());
        QVERIFY(!slider->property("enabled").toBool());
        QCOMPARE(slider->property("value").toInt(), 80);
        auto call = [&](const char *method, const QVariant &arg) {
            QVariant sent;
            QVERIFY(QMetaObject::invokeMethod(page.get(), method, Q_RETURN_ARG(QVariant, sent), Q_ARG(QVariant, arg)));
            QVERIFY2(sent.toBool(), method);
            QTRY_VERIFY(!page->property("busy").toBool());
        };
        // on: the slider's value; then the slider, snapped to a step; off: 100; on again: the last limit
        call("setEnabled", true);
        QCOMPARE(page->property("limit").toInt(), 80);
        QVERIFY(toggle->property("checked").toBool());
        QVERIFY(slider->property("enabled").toBool());
        call("commit", 54);
        QCOMPARE(page->property("limit").toInt(), 55);
        QCOMPARE(slider->property("value").toInt(), 55);
        call("setEnabled", false);
        QCOMPARE(page->property("limit").toInt(), 100);
        QVERIFY(!toggle->property("checked").toBool());
        QCOMPARE(slider->property("value").toInt(), 55);
        call("setEnabled", true);
        QCOMPARE(page->property("limit").toInt(), 55);
        // the slider below 50 stops at 50; at 100 it turns the limit off, and on again starts from 80
        call("commit", 20);
        QCOMPARE(page->property("limit").toInt(), 50);
        call("commit", 100);
        QVERIFY(!page->property("limiting").toBool());
        QVERIFY(!toggle->property("checked").toBool());
        call("setEnabled", true);
        QCOMPARE(page->property("limit").toInt(), 80);
        // the value the charger already holds starts nothing
        QVariant sent;
        QVERIFY(QMetaObject::invokeMethod(page.get(), "commit", Q_RETURN_ARG(QVariant, sent), Q_ARG(QVariant, 80)));
        QVERIFY(!sent.toBool());
        QFile calls(stubs("rec") + "/calls");
        QVERIFY(calls.open(QIODevice::ReadOnly));
        QCOMPARE(QString::fromUtf8(calls.readAll()).split('\n', Qt::SkipEmptyParts),
                 QStringList({"get", "set limit 80", "set limit 55", "set limit 100", "set limit 55", "set limit 50",
                              "set limit 100", "set limit 80"}));
    }
    void searchHasOnlyImplementedRoutesAndBackClearsIt() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        backend.search("STORAGE");
        QCOMPARE(backend.rows().size(), 1);
        backend.search("brightness");
        QCOMPARE(backend.rows().size(), 1);
        QCOMPARE(backend.rows().first().toMap()["id"].toString(), QString("display"));
        QVERIFY(backend.searching());
        backend.back();
        QVERIFY(!backend.searching());
        backend.search("nonexistent preference");
        QVERIFY(backend.rows().isEmpty());
        backend.activate("about");
        QCOMPARE(backend.page(), QString("root"));
        backend.search("About");
        backend.activate("about");
        QCOMPARE(backend.page(), QString("about"));
        QVERIFY(!backend.searching());
        backend.search("credits");
        backend.activate("credits");
        QCOMPARE(backend.page(), QString("credits"));
        backend.search("disclaimer");
        backend.activate("disclaimer");
        QCOMPARE(backend.page(), QString("disclaimer"));
    }
    void backGoesUpOneLevelAndTheTopLevelGoesHome() {
        QTemporaryDir dir;
        QVERIFY(dir.isValid());
        const auto marker = dir.filePath("home");
        const auto command = dir.filePath("omamobile-home");
        {
            QFile script(command);
            QVERIFY(script.open(QIODevice::WriteOnly));
            script.write("#!/bin/sh\necho home >>\"$1\"\n");
        }
        QVERIFY(QFile::setPermissions(command, QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner));
        Backend backend;
        backend.setBackendDir(stubs("off"));
        backend.setHomeCommand({command, marker});
        QSignalSpy home(&backend, &Backend::homeRequested);
        // A page and a search on it: Back leaves the search, then the page.
        backend.activate("about");
        backend.search("storage");
        backend.back();
        QVERIFY(!backend.searching());
        QCOMPARE(backend.page(), QString("about"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
        QCOMPARE(home.count(), 0);
        QVERIFY(!QFile::exists(marker));
        // The top level: the home screen, and Settings stays as it is.
        backend.back();
        QCOMPARE(home.count(), 1);
        QCOMPARE(backend.page(), QString("root"));
        QTRY_VERIFY(QFile::exists(marker));
        // A search at the top level is a level of its own.
        backend.search("about");
        backend.back();
        QVERIFY(!backend.searching());
        QCOMPARE(home.count(), 1);
        // Opened at the root again from outside (the launcher) with a page
        // open: the root is the top level, not a page with About behind it.
        backend.activate("about");
        QVERIFY(backend.Open("root"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
        QCOMPARE(home.count(), 2);
        // Opened on a page: Back goes to the root first.
        QVERIFY(backend.Open("about"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
        QCOMPARE(home.count(), 2);
        // No command (no shell): still no close and no error.
        backend.setHomeCommand({});
        backend.back();
        QCOMPARE(home.count(), 3);
    }
    void iconNamesCannotEscapeResources() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QVERIFY(backend.icon("../catalog").isEmpty());
        QVERIFY(backend.icon("unknown").isEmpty());
        QVERIFY(backend.icon("system").startsWith("data:image/svg+xml;base64,"));
    }
    void atomicThemeReplacementIsObserved() {
        const auto directory = QDir::homePath() + "/.local/state/omarchy/current/theme";
        QVERIFY(QDir().mkpath(directory));
        const auto path = directory + "/colors.toml";
        auto save = [&path](const QByteArray &text) {
            QSaveFile file(path);
            return file.open(QIODevice::WriteOnly) && file.write(text) == text.size() && file.commit();
        };
        QVERIFY(save("background = '#112233'\nforeground = '#eeeeee'\naccent = '#66aa88'\n"));
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QCOMPARE(backend.background(), QColor("#112233"));
        QVERIFY(save("background = '#ddeeff'\nforeground = '#112233'\naccent = '#557799'\n"));
        QTRY_COMPARE(backend.background(), QColor("#ddeeff"));
        QCOMPARE(backend.accent(), QColor("#557799"));
        QVERIFY(save("background = 'not-a-color'\n"));
        QTest::qWait(100);
        QCOMPARE(backend.background(), QColor("#ddeeff"));
    }
    void officialFontAndControlTokensObserveAtomicChanges() {
        const auto directory=QDir::homePath()+"/.local/state/omarchy/current/theme";
        QVERIFY(QDir().mkpath(directory));
        const auto save=[](const QString &path,const QByteArray &bytes) {
            QSaveFile file(path);
            return file.open(QIODevice::WriteOnly) && file.write(bytes)==bytes.size() && file.commit();
        };
        QVERIFY(save(directory+"/colors.toml","background='#112233'\nforeground='#eeeeee'\naccent='#66aa88'\nmuted='#778899'\n"));
        QVERIFY(save(directory+"/shell.toml","[font]\nbase-size=12\n[controls]\nnormal-fill-alpha=0.04\n"));
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QCOMPARE(backend.themeTokens()["fontScale"].toDouble(),1.0);
        QCOMPARE(backend.muted(),QColor("#778899"));
        const auto page=backend.page();
        QVERIFY(save(directory+"/shell.toml","[font]\nbase-size=18\nbody=19\n[controls]\nnormal-color='accent'\nnormal-fill-alpha=0.2\nfocus-border-width=2\n"));
        QTRY_COMPARE(backend.themeTokens()["fontScale"].toDouble(),1.5);
        QCOMPARE(backend.themeTokens()["font.body"].toInt(),19);
        QCOMPARE(backend.themeTokens()["focusBorderWidth"].toInt(),2);
        QCOMPARE(backend.page(),page);
    }
    void neutralPreviewAndUnknownValues() {
        DeviceInfoController info(true);
        QSignalSpy changed(&info, &DeviceInfoController::changed);
        info.refresh();
        QCOMPARE(changed.size(), 1);
        QVERIFY(!info.busy());
        QCOMPARE(info.info()["settingsVersion"].toString(), QString("0.1.0"));
        QCOMPARE(info.info()["model"].toString(), QString("Mobile device"));
        QVERIFY(info.info()["storageKnown"].toBool());
        QVERIFY(DeviceInfoController::formatBytes(0).isEmpty());
        QCOMPARE(DeviceInfoController::formatBytes(1000000000), QString("1.0 GB"));
        for (const auto &key : {"serial", "imei", "hostname", "username", "address"})
            QVERIFY(!info.info().contains(key));
    }
    void actualWindowAndReadOnlyAbout() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        backend.setHomeCommand({});
        DeviceInfoController info(true);
        QQmlApplicationEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("deviceInfo", &info);
        engine.load(QUrl("qrc:/Main.qml"));
        QCOMPARE(engine.rootObjects().size(), 1);
        auto *window = engine.rootObjects().first();
        auto *search = window->findChild<QObject *>("settingsSearch");
        QVERIFY(search);
        search->setProperty("text", "Storage");
        backend.search("Storage");
        QVERIFY(QMetaObject::invokeMethod(window, "goBack"));
        QVERIFY(!backend.searching());
        QCOMPARE(search->property("text").toString(), QString());
        // Escape (the shell's Back) at the top level asks for the home screen
        // and leaves the window open; it used to close the app.
        QSignalSpy home(&backend, &Backend::homeRequested);
        QVERIFY(QMetaObject::invokeMethod(window, "goBack"));
        QCOMPARE(home.count(), 1);
        QVERIFY(window->property("visible").toBool());
        QVERIFY(backend.navigate("about"));
        QTRY_COMPARE(info.info()["model"].toString(), QString("Mobile device"));

    }
    void creditsFileFormat() {
        QString why;
        QCOMPARE(Backend::parseCredits(R"({"people":[{"login":"ab-1"},{"login":"C"}]})", &why).size(), 2);
        for (const char *bad : {"", "[]", R"({"people":[]})", R"({"people":[{"name":"A"}]})",
                R"({"people":[{"name":"A","login":"x"}]})", R"({"people":[{"login":"x","email":"a@b.c"}]})",
                R"({"people":[{"login":"bad login"}]})", R"({"people":[{"login":"x"},{"login":"X"}]})"}) {
            why.clear();
            QVERIFY2(Backend::parseCredits(bad, &why).isEmpty(), bad);
            QVERIFY2(!why.isEmpty(), bad);
        }
    }
    void bundledCreditsAndCreditsPage() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        backend.setHomeCommand({});
        const auto people = backend.credits();
        QVERIFY(people.size() > 5);
        for (const auto &p : people) {
            QVERIFY(!p.toMap()["login"].toString().isEmpty());
            QVERIFY(!p.toMap().contains("name"));
        }
        QVERIFY(backend.catalogProblems().isEmpty());
        QVERIFY(backend.navigate("about"));
        QVERIFY(backend.navigate("credits"));
        QCOMPARE(backend.title(), QString("Credits"));
        backend.back();
        QCOMPARE(backend.page(), QString("about"));
        QVERIFY(backend.navigate("disclaimer"));
        QCOMPARE(backend.title(), QString("Disclaimer"));
        backend.back();
        QCOMPARE(backend.page(), QString("about"));
        // The real window: the Credits page lists everyone, the About page has the row and the disclaimer.
        DeviceInfoController info(true);
        QQmlApplicationEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("deviceInfo", &info);
        engine.load(QUrl("qrc:/Main.qml"));
        QCOMPARE(engine.rootObjects().size(), 1);
        auto *window = engine.rootObjects().first();
        QTRY_VERIFY(window->findChild<QObject *>("creditsRow"));
        QVERIFY(window->findChild<QObject *>("disclaimer"));
        {
            // Two columns, in order, and the kernel alone across both.
            // Repeater delegates are visual children, not QObject children, so walk the item tree.
            std::function<QQuickItem *(QQuickItem *, const QString &)> find = [&](QQuickItem *at, const QString &name) -> QQuickItem * {
                if (at->objectName() == name) return at;
                for (auto *child : at->childItems()) if (auto *hit = find(child, name)) return hit;
                return nullptr;
            };
            auto *root = qobject_cast<QQuickWindow *>(window)->contentItem();
            const auto item = [&](const char *key) { return find(root, QString("fact-") + key); };
            QTRY_VERIFY(item("kernel") && item("kernel")->width() > 0);
            const char *keys[] = {"manufacturer", "memory", "architecture", "omarchyVersion", "shellVersion", "settingsVersion"};
            for (int i = 0; i < 6; ++i) {
                QVERIFY2(item(keys[i]), keys[i]);
                QCOMPARE(item(keys[i])->x() > 1, i % 2 == 1);
                if (i > 1) QVERIFY(item(keys[i])->y() > item(keys[i - 2])->y());
                if (i % 2) QCOMPARE(item(keys[i])->y(), item(keys[i - 1])->y());
            }
            QVERIFY(item("kernel")->x() < 1);
            QVERIFY(item("kernel")->y() > item("shellVersion")->y());
            QVERIFY(item("kernel")->width() > item("memory")->x() + item("memory")->width() - 2);
        }
        QVERIFY(backend.navigate("credits"));
        QTRY_VERIFY(window->findChild<QObject *>("creditsList"));
        QCOMPARE(window->findChild<QObject *>("creditsList")->property("count").toInt(), int(people.size()));
        QVERIFY(window->findChild<QObject *>("creditsList")->property("atYBeginning").toBool());
        {
            // The intro is whole and above the list, not clipped in the list's header.
            auto *intro = window->findChild<QQuickItem *>("creditsIntro");
            auto *list = window->findChild<QQuickItem *>("creditsList");
            QVERIFY(intro && list);
            QTRY_VERIFY(intro->height() > 0 && list->height() > 0);
            QVERIFY(intro->y() >= 0);
            QCOMPARE(intro->parentItem(), list->parentItem());
            QVERIFY(list->y() >= intro->y() + intro->height());
            QCOMPARE(intro->height(), intro->implicitHeight());
            QVERIFY(intro->property("lineCount").toInt() > 1);
        }
        QVERIFY(QMetaObject::invokeMethod(window, "goBack"));
        QCOMPARE(backend.page(), QString("about"));
        QTRY_VERIFY(window->findChild<QObject *>("creditsRow"));
        QVERIFY(!window->findChild<QObject *>("creditsList") || !window->findChild<QObject *>("creditsList")->property("visible").toBool());
        // The About row opens the Disclaimer page; its four sections keep the sourced wording.
        QVERIFY(QMetaObject::invokeMethod(window->findChild<QObject *>("disclaimer"), "clicked"));
        QCOMPARE(backend.page(), QString("disclaimer"));
        QTRY_VERIFY(window->findChild<QObject *>("disclaimerPage"));
        {
            std::function<QString(QQuickItem *)> text = [&](QQuickItem *at) {
                QString all = at->property("text").toString() + "\n";
                for (auto *child : at->childItems()) all += text(child);
                return all;
            };
            std::function<int(QQuickItem *)> sections = [&](QQuickItem *at) {
                int n = at->objectName().startsWith("disclaimer-") ? 1 : 0;
                for (auto *child : at->childItems()) n += sections(child);
                return n;
            };
            auto *root = qobject_cast<QQuickWindow *>(window)->contentItem();
            QTRY_COMPARE(sections(root), 4);
            const QString all = text(root);
            QVERIFY(all.contains("It isn't an official Omarchy or Basecamp product."));
            QVERIFY(all.contains("On the Pixel 7 Pro the installer writes only slot B"));
            QVERIFY(all.contains("without warranty of any kind"));
        }
        QVERIFY(QMetaObject::invokeMethod(window, "goBack"));
        QCOMPARE(backend.page(), QString("about"));
    }
private:
    // Stand-ins for backends/charge.sh, backends/accessibility.sh and backends/apps.sh, so no test reads a backend
    // installed on the host: "on" answers like a phone with a declared charge limit and both Omarchy accessibility
    // commands, "off" like one with neither; both answer the same two apps.
    QString stubs(const QString &name) const { return m_stubs.filePath(name); }
    QTemporaryDir m_stubs;
};
QTEST_MAIN(CoreTests)
#include "core_tests.moc"
