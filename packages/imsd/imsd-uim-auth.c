/* imsd-uim-auth: one AUTHENTICATE in the card's provisioning USIM through
 * QMI UIM Authenticate (0x0034) over QRTR node 0, for modems/cards where a
 * UIM logical channel to the USIM cannot be opened (the card answers the
 * SELECT on a new channel with '6A 82').
 *
 *   imsd-uim-auth <slot> <context> <hex data>
 *     slot     QMI slot (1-based) imsd selected; must be the primary GW
 *              provisioning slot (session type 0 is used)
 *     context  3 = 3G security context (USIM AKA), 11 = IMS AKA (ISIM)
 *     data     the AUTHENTICATE data: L(RAND) RAND L(AUTN) AUTN, as hex
 *
 * Prints "sw=XXXX" (card status word; 9000 when the modem returns success
 * without one), "content=HEX" with the card's response body (DB.../DC...)
 * when there is one, or "error=..." on a QMI failure. Exit 0 with content,
 * 1 otherwise, 2 on a usage or transport error. Never prints identifiers.
 * SPDX-License-Identifier: GPL-3.0-only */
#include <libqmi-glib.h>
#include <libqrtr-glib.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static GMainLoop *loop; static GAsyncResult *R;
static void done(GObject *o, GAsyncResult *r, gpointer u) { (void)o; (void)u; R = g_object_ref(r); g_main_loop_quit(loop); }
static GAsyncResult *wait_res(void) { R = NULL; g_main_loop_run(loop); return R; }
static int fail(const char *w, GError *e) { printf("error=%s: %s\n", w, e ? e->message : "unknown"); return 2; }

static int hexval(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

int main(int argc, char **argv) {
    if (argc != 4) { fprintf(stderr, "usage: imsd-uim-auth <slot> <context> <hex data>\n"); return 2; }
    int slot = atoi(argv[1]), context = atoi(argv[2]);
    size_t hl = strlen(argv[3]);
    if (slot < 1 || slot > 5 || context < 0 || context > 255 || hl == 0 || hl % 2 || hl / 2 > 255) { fprintf(stderr, "imsd-uim-auth: bad arguments\n"); return 2; }
    guint8 data[255]; size_t dl = hl / 2;
    for (size_t i = 0; i < dl; i++) {
        int h = hexval(argv[3][2 * i]), l = hexval(argv[3][2 * i + 1]);
        if (h < 0 || l < 0) { fprintf(stderr, "imsd-uim-auth: bad hex\n"); return 2; }
        data[i] = (guint8)(h << 4 | l);
    }

    GError *e = NULL;
    loop = g_main_loop_new(NULL, FALSE);
    qrtr_bus_new(1000, NULL, done, NULL);
    QrtrBus *bus = qrtr_bus_new_finish(wait_res(), &e); if (!bus) return fail("qrtr bus", e);
    qrtr_bus_wait_for_node(bus, 0, 5000, NULL, done, NULL);
    QrtrNode *node = qrtr_bus_wait_for_node_finish(bus, wait_res(), &e); if (!node) return fail("qrtr node", e);
    qmi_device_new_from_node(node, NULL, done, NULL);
    QmiDevice *dev = qmi_device_new_from_node_finish(wait_res(), &e); if (!dev) return fail("device", e);
    qmi_device_open(dev, QMI_DEVICE_OPEN_FLAGS_NONE, 10, NULL, done, NULL);
    if (!qmi_device_open_finish(dev, wait_res(), &e)) return fail("open", e);
    qmi_device_allocate_client(dev, QMI_SERVICE_UIM, QMI_CID_NONE, 10, NULL, done, NULL);
    QmiClient *uim = qmi_device_allocate_client_finish(dev, wait_res(), &e); if (!uim) return fail("uim client", e);

    int rc = 1;
    /* session type 0 (primary GW provisioning) addresses the card in the
     * primary provisioning slot: check that it is the slot imsd chose */
    qmi_client_uim_get_card_status(QMI_CLIENT_UIM(uim), NULL, 10, NULL, done, NULL);
    QmiMessageUimGetCardStatusOutput *cs = qmi_client_uim_get_card_status_finish(QMI_CLIENT_UIM(uim), wait_res(), &e);
    guint16 gw = 0xffff, x1, gw2, x12; GArray *cards = NULL;
    if (!cs || !qmi_message_uim_get_card_status_output_get_result(cs, &e) ||
        !qmi_message_uim_get_card_status_output_get_card_status(cs, &gw, &x1, &gw2, &x12, &cards, &e)) {
        rc = fail("card status", e); goto out;
    }
    if (gw == 0xffff || (gw >> 8) + 1 != slot) { printf("error=slot %d is not the primary provisioning slot\n", slot); goto out; }

    QmiMessage *m = qmi_message_new(QMI_SERVICE_UIM, qmi_client_get_cid(uim), qmi_client_get_next_transaction_id(uim), 0x0034);
    gsize off = qmi_message_tlv_write_init(m, 0x01, &e);              /* Session information */
    if (!off && e) { rc = fail("tlv", e); goto out; }
    qmi_message_tlv_write_guint8(m, 0x00, NULL);                     /* primary GW provisioning */
    qmi_message_tlv_write_guint8(m, 0x00, NULL);                     /* AID length 0 */
    qmi_message_tlv_write_complete(m, off, NULL);
    off = qmi_message_tlv_write_init(m, 0x02, &e);                    /* Authentication data */
    qmi_message_tlv_write_guint8(m, (guint8)context, NULL);
    qmi_message_tlv_write_guint16(m, QMI_ENDIAN_LITTLE, (guint16)dl, NULL);
    for (size_t i = 0; i < dl; i++) qmi_message_tlv_write_guint8(m, data[i], NULL);
    if (!qmi_message_tlv_write_complete(m, off, &e)) { rc = fail("tlv", e); goto out; }

    qmi_device_command_full(dev, m, NULL, 20, NULL, done, NULL);
    QmiMessage *r = qmi_device_command_full_finish(dev, wait_res(), &e);
    if (!r) { rc = fail("authenticate", e); goto out; }
    guint16 l; const guint8 *t = qmi_message_get_raw_tlv(r, 0x02, &l);
    gboolean ok = t && l >= 4 && (t[0] | t[1] << 8) == 0;
    guint16 qerr = (t && l >= 4) ? (guint16)(t[2] | t[3] << 8) : 0xffff;
    const guint8 *sw = qmi_message_get_raw_tlv(r, 0x10, &l);
    if (sw && l >= 2) printf("sw=%02X%02X\n", sw[0], sw[1]);
    else if (ok) printf("sw=9000\n");
    const guint8 *c = qmi_message_get_raw_tlv(r, 0x11, &l);
    if (c && l >= 2) {
        guint16 n = (guint16)(c[0] | c[1] << 8);
        if (n > l - 2) n = l - 2;
        if (n > 0) {
            printf("content=");
            for (guint16 i = 0; i < n; i++) printf("%02X", c[2 + i]);
            printf("\n");
            rc = 0;
        }
    }
    if (!ok) printf("error=qmi %u (%s)\n", qerr, qmi_protocol_error_get_string((QmiProtocolError)qerr) ? qmi_protocol_error_get_string((QmiProtocolError)qerr) : "?");
out:
    qmi_device_release_client(dev, uim, QMI_DEVICE_RELEASE_CLIENT_FLAGS_RELEASE_CID, 10, NULL, done, NULL);
    qmi_device_release_client_finish(dev, wait_res(), NULL);
    return rc;
}
