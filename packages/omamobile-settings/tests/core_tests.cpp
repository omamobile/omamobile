// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Marsel Nenaj
#include "backend.h"
#include "deviceinfocontroller.h"
#include <QQuickItem>
#include <QQuickWindow>
#include <functional>
#include "actionrunner.h"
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
            QFile n(stubs(it.key()) + "/notifications.sh");
            QVERIFY(n.open(QIODevice::WriteOnly));
            n.write(it.key() == "on"
                ? "printf '{\"lock\":{\"available\":true,\"hide\":false,\"keypad\":true},\"history\":{\"available\":true,\"count\":3},\"args\":\"%s\"}\\n' \"$*\"\n"
                : "printf '%s\\n' '{\"lock\":{\"available\":false},\"history\":{\"available\":false}}'\n");
            QFile a(stubs(it.key()) + "/accessibility.sh");
            QVERIFY(a.open(QIODevice::WriteOnly));
            a.write(it.key() == "on"
                ? "printf '%s\\n' '{\"text\":{\"available\":true,\"size\":14,\"sizes\":[12,14,16,18]},\"animations\":{\"available\":true,\"on\":false}}'\n"
                : "printf '%s\\n' '{\"text\":{\"available\":false},\"animations\":{\"available\":false}}'\n");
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
        QCOMPARE(on.rows().size(), 4);
        QTRY_COMPARE(on.rows().size(), 5);
        Backend off;
        off.setBackendDir(stubs("off"));
        off.setToolAvailable("charge", true);
        QTRY_COMPARE(off.rows().size(), 4); // the probe's answer clears it
    }
    void navigationRejectsUnknownAndHiddenActions() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QVERIFY(backend.catalogProblems().isEmpty());
        QCOMPARE(backend.rows().size(), 4); // the Battery row waits for the charge backend, absent here
        backend.setToolAvailable("charge", true);
        QCOMPARE(backend.rows().size(), 5);
        backend.setToolAvailable("charge", false);
        QCOMPARE(backend.rows().size(), 4);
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
    void notificationsPageGoesBackToRoot() {
        Backend backend;
        backend.setBackendDir(stubs("off"));
        QVERIFY(backend.navigate("notifications"));
        QCOMPARE(backend.page(), QString("notifications"));
        backend.back();
        QCOMPARE(backend.page(), QString("root"));
        backend.search("lock screen");
        QCOMPARE(backend.rows().size(), 1);
        QCOMPARE(backend.rows().first().toMap()["id"].toString(), QString("notifications"));
    }
    void runnerTakesTheNotificationsVerbs() {
        ActionRunner runner;
        runner.setBackendDir(stubs("on"));
        QSignalSpy done(&runner, &ActionRunner::finished);
        const int ok = runner.run("notifications", {"set", "lockhide", "on"});
        const int bad = runner.run("notifications", {"set", "lock-hide", "on"});
        QTRY_COMPARE(done.count(), 2);
        for (const auto &call : done) {
            if (call.at(2).toInt() == ok) QCOMPARE(call.at(1).toMap().value("args").toString(), QString("set lockhide on"));
            else { QCOMPARE(call.at(2).toInt(), bad); QCOMPARE(call.at(1).toMap().value("error").toString(), QString("bad argument")); }
        }
    }
    void notificationsPageShowsOnlyWhatTheBackendOffers_data() {
        QTest::addColumn<QString>("stub");
        QTest::newRow("available") << "on";
        QTest::newRow("not available") << "off";
    }
    void notificationsPageShowsOnlyWhatTheBackendOffers() {
        QFETCH(QString, stub);
        ActionRunner runner;
        runner.setBackendDir(stubs(stub));
        Backend backend; // outlives the engine: the style singleton reads it until the engine goes
        backend.setBackendDir(stubs(stub));
        QQmlEngine engine;
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("actions", &runner);
        QQmlComponent component(&engine, QUrl("qrc:/NotificationsPage.qml"));
        std::unique_ptr<QObject> page(component.create());
        QVERIFY2(page, qPrintable(component.errorString()));
        // the page runs `notifications get` through the runner (the stub, not an installed backend) and shows its answer
        QTRY_VERIFY(!page->property("busy").toBool());
        QCOMPARE(page->property("lockAvailable").toBool(), stub == "on");
        QCOMPARE(page->property("histAvailable").toBool(), stub == "on");
        QCOMPARE(page->property("count").toInt(), stub == "on" ? 3 : -1);
        QCOMPARE(page->property("hide").toString(), stub == "on" ? QString("off") : QString());
        QCOMPARE(page->property("status").toString().isEmpty(), stub == "on");
        if (stub == "off") return;
        const QVariantMap lockOn{{"available", true}, {"hide", true}, {"keypad", true}};
        // a failed clear keeps its error over the next refresh; a timed-out history read is shown
        page->setProperty("setting", true);
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"lock", lockOn}, {"history", QVariantMap{{"available", true}, {"count", 1}}}, {"error", "some notifications are still stored"}}));
        QCOMPARE(page->property("count").toInt(), 1);
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"lock", lockOn}, {"history", QVariantMap{{"available", true}, {"count", 1}}}}));
        QCOMPARE(page->property("status").toString(), QString("some notifications are still stored"));
        page->setProperty("failed", false);
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"lock", lockOn}, {"history", QVariantMap{{"available", true}, {"count", 2}, {"error", "the notification service did not answer in time"}}}}));
        QCOMPARE(page->property("status").toString(), QString("the notification service did not answer in time"));
        // an answer with no state (the runner's own error) keeps what is shown
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"error", "x"}}));
        QCOMPARE(page->property("count").toInt(), 2);
        QCOMPARE(page->property("hide").toString(), QString("on"));
        // a failed lock screen set stays over a poll that finds nothing stored; a failed clear does not
        page->setProperty("failed", false);
        page->setProperty("setting", true);
        page->setProperty("action", "set");
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"lock", lockOn}, {"history", QVariantMap{{"available", true}, {"count", 2}}}, {"error", "the lock screen setting did not change"}}));
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"lock", lockOn}, {"history", QVariantMap{{"available", true}, {"count", 0}}}}));
        QCOMPARE(page->property("status").toString(), QString("the lock screen setting did not change"));
        page->setProperty("failed", false);
        page->setProperty("setting", true);
        page->setProperty("action", "clear");
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"lock", lockOn}, {"history", QVariantMap{{"available", true}, {"count", 1}}}, {"error", "some notifications are still stored"}, {"still_stored", true}}));
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"lock", lockOn}, {"history", QVariantMap{{"available", true}, {"count", 0}}}}));
        QCOMPARE(page->property("status").toString(), QString());
        // a clear whose dismissAll failed (cards on screen not cleared) keeps its error over a poll that finds 0 stored
        page->setProperty("failed", false);
        page->setProperty("setting", true);
        page->setProperty("action", "clear");
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"lock", lockOn}, {"history", QVariantMap{{"available", true}, {"count", 0}}}, {"error", "the notification service did not clear the notifications on screen"}}));
        QMetaObject::invokeMethod(page.get(), "apply", QVariant(QVariantMap{{"lock", lockOn}, {"history", QVariantMap{{"available", true}, {"count", 0}}}}));
        QCOMPARE(page->property("status").toString(), QString("the notification service did not clear the notifications on screen"));
        // while a clear runs, the page says so (the stub answers it afterwards)
        QMetaObject::invokeMethod(page.get(), "run", Q_ARG(QVariant, QVariantList{"clear"}));
        QCOMPARE(page->property("status").toString(), QString("Clearing notifications..."));
        QTRY_VERIFY(!page->property("busy").toBool());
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
        QVERIFY(backend.icon("notifications").startsWith("data:image/svg+xml;base64,"));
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
    // Stand-ins for backends/charge.sh, backends/notifications.sh and backends/accessibility.sh, so no test reads a
    // backend installed on the host: "on" answers like a phone with a declared charge limit, the lock screen setting,
    // the notification history and both Omarchy accessibility commands, "off" like one with none of them.
    QString stubs(const QString &name) const { return m_stubs.filePath(name); }
    QTemporaryDir m_stubs;
};
QTEST_MAIN(CoreTests)
#include "core_tests.moc"
