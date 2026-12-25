# SPDX-License-Identifier: MIT
# shellcheck shell=sh
# shellcheck disable=SC2016,SC2154
# D1 4 KiB vs_drm only. Label writes by the calling instruction.
# E/C have a CRTC pointer in x2. Never fetch it. H saves the enable flag.
stock_frame_sites='
        E:vs_dc_enable+0x21c
        C:vs_dc_commit+0x560
        H:dc_hw_enable_shadow_register+0x40
        L:dc_hw_enable_shadow_register+0xb0
        D:dc_hw_enable_shadow_register+0x298
        B:dc_hw_enable_shadow_register+0x350
        S:dc_hw_enable_shadow_register+0x3b4
        P:dc_hw_start_trigger+0x1d4
        A:dc_hw_get_be_interrupt+0xac
        M:online_trigger+0x148
        N:online_trigger+0x214
        O:online_trigger+0x1a0
        R:online_trigger+0x268
        T:dc_hw_start_trigger+0x388
        X:dc_hw_start_trigger+0xac
        F:vs_crtc_enable_vblank+0x68
        W:vs_drm_vblank_enable_work_thread+0x54
        G:vs_dc_enable_vblank+0x28
        V:dc_hw_enable_vblank_irqs+0x208
        I:dc_be_isr+0x54
        Z:dc_hw_get_be_interrupt+0x150
'

stock_te_sites='
        on vs_drm:vs_crtc_atomic_enable+0x324
        on_end vs_drm:vs_crtc_atomic_enable+0x328
        flush vs_drm:vs_crtc_atomic_flush+0x48
        flush_ret vs_drm:vs_crtc_atomic_flush+0x4c a=%x0:x32
        tail vs_drm:vs_drm_atomic_commit_tail+0x3b0
        tail_ret vs_drm:vs_drm_atomic_commit_tail+0x3b4 a=%x0:x32
        tail_put vs_drm:vs_drm_atomic_commit_tail+0x40c
        panel gs_panel:gs_panel_wait_for_vsync_done+0x34
        outer gs_panel:gs_panel_wait_for_vsync_done+0x38 a=%x0:x32
        wait gs_panel:gs_panel_wait_for_vsync_done+0x68
        done gs_panel:gs_panel_wait_for_vsync_done+0x6c
        put gs_panel:gs_panel_wait_for_vsync_done+0x70
        put_end gs_panel:gs_panel_wait_for_vsync_done+0x74
        inner drm_wait_one_vblank+0x50 a=%x19:x32 b=%x0:x32
        base drm_wait_one_vblank+0x98 a=%x25:x64 b=%x8:x64
        compare drm_wait_one_vblank+0x10c a=%x25:x64 b=%x8:x64
        finish drm_wait_one_vblank+0x158 a=%x0:x32
        drop drm_wait_one_vblank+0x174 a=%x1:x32
        enable vs_drm:dc_hw_enable_vblank_irqs+0x1d4 a=%x1:x32 b=%x2:x32 c=%x20:x32 d=%x25:x32 e=%x28:x32
        clear vs_drm:dc_hw_enable_vblank_irqs+0x104 a=%x1:x32 b=%x2:x32
        reset vs_drm:vs_dc_pm_runtime_suspend+0x15c
        check vs_drm:vs_dc_check_interrupts+0x30
        other vs_drm:dc_isr+0x28
        read vs_drm:dc_hw_get_interrupt+0x30
        dispatch vs_drm:vs_dc_handle_interrupts+0xd4
        be vs_drm:dc_be_isr+0xb8
        rise vs_drm:dc_handle_per_display_interrupts+0x12c a=%x21:x32 b=%x19:x32 c=%x8:x32
        fall vs_drm:dc_handle_per_display_interrupts+0x20c a=%x21:x32 b=%x19:x32 c=%x8:x32
        select_r vs_drm:dc_handle_per_display_interrupts+0x1d4 a=%x22:x32
        select_f vs_drm:dc_handle_per_display_interrupts+0x234 a=%x8:x32
        call_r vs_drm:dc_handle_per_display_interrupts+0x1e0 a=%x21:x32
        ret_r vs_drm:dc_handle_per_display_interrupts+0x1e4 a=%x0:x32
        call_f vs_drm:dc_handle_per_display_interrupts+0x248 a=%x21:x32
        ret_f vs_drm:dc_handle_per_display_interrupts+0x24c a=%x0:x32
        call_v vs_drm:dc_handle_per_display_interrupts+0x1a0 a=%x21:x32
        ret_v vs_drm:dc_handle_per_display_interrupts+0x1a4 a=%x0:x32
        update drm_handle_vblank+0x74 a=%x22:x32
        wake drm_handle_vblank+0x90 a=%x22:x32
        add drm_update_vblank_count+0x1bc a=%x20:x32 b=%x23:x32
'

stock_frame_probes() {
    while read -r name symbol args; do
        [ -n "$name" ] || continue
        printf 'p:grizzly_frame/gte_%s %s %s\n' "$name" "$symbol" "$args" >> "$composer_tracefs/kprobe_events" || return 1
    done <<EOF_TE
$stock_te_sites
EOF_TE
    for spec in $stock_frame_sites; do
        code=${spec%%:*}
        case $code in
            F|W|G|I) args='' ;;
            Z) args='word=%x0:x32 status=%x22:x32 offset=%x25:x32 one=%x26:x32 two=%x28:x32' ;;
            E|C) args='arg=%x1:x8' ;;
            H) args='arg=%x1:x8 val=%x2:x8' ;;
            *) args='arg=%x1:x32 val=%x2:x32' ;;
        esac
        printf 'p:grizzly_frame/grc_%s vs_drm:%s %s\n' "$code" "${spec#*:}" "$args" >> "$composer_tracefs/kprobe_events" || return 1
    done
}

stock_frame_cleanup() (
    ring=$composer_tracefs/instances/grizzly_frame
    [ "${frame_owned:-}" = yes ] || return 0
    printf '0\n' > "$ring/tracing_on" || :
    printf '0\n' > "$ring/events/enable" || :
    "$bb" rmdir "$ring" || :
    for site in mode submit returned; do
        printf '%s\n' "-:grizzly_frame/$site" >> "$composer_tracefs/uprobe_events" || :
    done
    for spec in $stock_frame_sites; do
        printf '%s\n' "-:grizzly_frame/grc_${spec%%:*}" >> "$composer_tracefs/kprobe_events" || :
    done
    while read -r name rest; do
        [ -n "$name" ] || continue
        printf '%s\n' "-:grizzly_frame/gte_$name" >> "$composer_tracefs/kprobe_events" || :
    done <<EOF_TE
$stock_te_sites
EOF_TE
    for site in grc_pending grc_mode; do
        printf '%s\n' "-:grizzly_frame/$site" >> "$composer_tracefs/kprobe_events" || :
    done
)

stock_frame_arm() {
    # Binder arm already verified the D1 HAL hash and defined the client probes.
    "$bb" awk '
        $3 == "dc_hw_get_be_interrupt" && $4 == "[vs_drm]" { pending++ }
        NF == 3 && $3 == "drm_atomic_set_mode_prop_for_crtc" { mode++ }
        END { exit !(pending == 1 && mode == 1) }
    ' /proc/kallsyms || return 1
    # Linux can assign a different IRQ number in the restricted boot. The BE
    # has many leaves; output-0 frame-start is inner SGIA input 4 at f46e020.
    composer_display_irq=$("$bb" awk '
        $1 ~ /^[0-9]+:$/ && $NF == "f600000.dc9x00:dpu_be@80000" {
            for (i=2; i+3<NF; i++) {
                if ($i == "GIA" && $(i+1) == "4" && $(i+2) == "Level" &&
                    $(i+3) == "-dpu_multicast_aggr_1@f46e020") {
                    sub(/:$/, "", $1); irq=$1; count++; break
                }
            }
        }
        END { if (count != 1) exit 1; print irq }
    ' /proc/interrupts) || {
        stock_inventory_log 'No unique stock output-0 IRQ for frame trace'
        return 1
    }
    [ ! -e "$composer_tracefs/events/grizzly_frame" ] &&
        "$bb" mkdir "$composer_tracefs/instances/grizzly_frame" || return 1
    frame_owned=yes
    stock_frame_enable
}

stock_frame_enable() (
    ring=$composer_tracefs/instances/grizzly_frame
    hal=/grizzly-composer-root/vendor/bin/hw/android.hardware.composer.drm-hwc3-service
    printf '0\n' > "$ring/tracing_on" &&
        printf 'mono\n' > "$ring/trace_clock" &&
        printf '1\n' > "$ring/options/record-tgid" &&
        printf '0\n' > "$ring/options/overwrite" &&
        printf '4096\n' > "$ring/buffer_size_kb" || return 1
    stock_frame_probes || return 1
    # Copy the existing ISR result and only the presence of a kernel mode blob.
    printf '%s\n' 'p:grizzly_frame/grc_pending vs_drm:dc_hw_get_be_interrupt+0x98 value=%x0:x32 bank=%x21:x32' >> "$composer_tracefs/kprobe_events" &&
        printf '%s\n' 'p:grizzly_frame/grc_mode drm_atomic_set_mode_prop_for_crtc blob=%x1:x64' >> "$composer_tracefs/kprobe_events" &&
        printf 'blob != 0\n' > "$ring/events/grizzly_frame/grc_mode/filter" &&
        printf 'p:grizzly_frame/mode %s:0xa4af8 id=%%x2:u32\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
        printf 'p:grizzly_frame/submit %s:0xa529c flags=%%x2:x32\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
        printf 'p:grizzly_frame/returned %s:0xa52a0 rc=%%x0:s32\n' "$hal" >> "$composer_tracefs/uprobe_events" || return 1
    for site in irq_handler_entry irq_handler_exit; do
        printf 'irq == %s\n' "$composer_display_irq" > "$ring/events/irq/$site/filter" &&
            printf '1\n' > "$ring/events/irq/$site/enable" || return 1
    done
    for site in dma_fence_init dma_fence_signaled; do
        printf '%s\n' 'driver == "vs-drm"' > "$ring/events/dma_fence/$site/filter" &&
            printf '1\n' > "$ring/events/dma_fence/$site/enable" || return 1
    done
    for site in hal_init client_create client_error_a client_error_b client_ok; do
        printf '1\n' > "$ring/events/grizzly_binder/$site/enable" || return 1
    done
    printf '1\n' > "$ring/events/grizzly_frame/enable" &&
        printf '1\n' > "$ring/tracing_on"
)
