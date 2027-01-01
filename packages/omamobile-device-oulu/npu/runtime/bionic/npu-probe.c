// SPDX-License-Identifier: MIT
/*
 * npu-probe.c - small bionic smoke test for the oulu NPU runtime chroot.
 *
 * It only dlopen()s the owner-extracted vendor libraries and looks up their
 * public API symbols. It never opens /dev/apusys by itself, never runs a
 * model and never writes anything, so it is safe as the first check inside
 * the chroot (and under qemu-aarch64-static offline).
 *
 * Build (Android NDK r28, API 34):
 *   aarch64-linux-android34-clang -O2 -Wall -Wextra -Werror \
 *       -o npu-probe npu-probe.c -ldl
 * Run inside the chroot (or offline via the launcher's qemu mode):
 *   npu-probe [--json] [LIBRARY ...]
 */
#include <dlfcn.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

struct sym_list {
	const char *lib;
	const char *const *syms;
};

static const char *const syms_apu_mdw[] = {
	"apusysSession_createInstance",
	"apusysSession_deleteInstance",
	"apusysSession_queryInfo",
	"apusysSession_queryDeviceNum",
	"apusysSession_memAlloc",
	"apusysSession_memFree",
	"apusysSession_memMapDeviceVa",
	"apusysSession_memImportWithFlag",
	"apusysCmd_run",
	"apusysCmd_runAsync",
	"apusysCmd_wait",
	"apusysSubCmd_create",
	NULL,
};

static const char *const syms_neuron_adapter[] = {
	"NeuronModel_create",
	"NeuronModel_free",
	"NeuronModel_addOperand",
	"NeuronModel_setOperandValue",
	"NeuronModel_addOperation",
	"NeuronModel_identifyInputsAndOutputs",
	"NeuronModel_finish",
	"NeuronCompilation_create",
	"NeuronCompilation_createForDevices",
	"NeuronCompilation_setPreference",
	"NeuronCompilation_setCaching",
	"NeuronCompilation_finish",
	"NeuronCompilation_getCompiledNetworkSize",
	"NeuronCompilation_storeCompiledNetwork",
	"NeuronExecution_create",
	"NeuronExecution_setInput",
	"NeuronExecution_setOutput",
	"NeuronExecution_compute",
	"NeuronExecution_startCompute",
	"NeuronExecution_wait",
	NULL,
};

static const char *const syms_neuron_runtime[] = {
	"NeuronRuntime_create",
	"NeuronRuntime_delete",
	"NeuronRuntime_loadNetworkFromBuffer",
	"NeuronRuntime_loadNetworkFromFile",
	"NeuronRuntime_setInput",
	"NeuronRuntime_setOutput",
	"NeuronRuntime_inference",
	"NeuronRuntime_inferenceEnqueue",
	"NeuronRuntime_inferenceFenced",
	NULL,
};

static const char *const syms_sl_driver[] __attribute__((unused)) = {
	"SL_ANeuralNetworks_getSLDriverImpl",
	"ANeuralNetworks_getDeviceCount",
	"ANeuralNetworks_getDevice",
	"ANeuralNetworksDevice_getName",
	"ANeuralNetworksCompilation_create",
	"ANeuralNetworksExecution_create",
	NULL,
};

static const char *const syms_neuron_wrapper[] = {
	"NeuronRuntime_create",
	"NeuronRuntime_loadNetworkFromFile",
	"NeuronRuntime_inference",
	NULL,
};

static const char *const syms_usdk[] __attribute__((unused)) = {
	"NeuronModel_create",
	"NeuronModel_addOperand",
	"NeuronModel_addOperation",
	"NeuronModel_finish",
	"NeuronCompilation_createForDevices",
	"NeuronCompilation_compile",
	"NeuronExecution_create",
	"NeuronExecution_compute",
	NULL,
};

static const struct sym_list lists[] = {
	{ "libapu_mdw.so", syms_apu_mdw },
	{ "libapu_mdw_batch.so", NULL },
	{ "libneuron_runtime.so", syms_neuron_runtime },
	{ "libneuron_runtime.7.so", NULL },
	{ "libneuron_adapter_mgvi.so", syms_neuron_adapter },
	{ "libneuron_wrapper.so", syms_neuron_wrapper },
	/* Pass explicitly when wanted: libneuronusdk_adapter.mtk.so's
	 * constructor busy-waits under qemu-user (fine on real aarch64) and
	 * libneuralnetworks_sl_driver_mtk_prebuilt.so is the NNAPI path. */
};

static const char *const *syms_for(const char *name)
{
	for (size_t i = 0; i < sizeof(lists) / sizeof(lists[0]); i++)
		if (!strcmp(lists[i].lib, name))
			return lists[i].syms;
	if (!strcmp(name, "libneuronusdk_adapter.mtk.so"))
		return syms_usdk;
	if (!strcmp(name, "libneuralnetworks_sl_driver_mtk_prebuilt.so"))
		return syms_sl_driver;
	return NULL;
}

int main(int argc, char **argv)
{
	bool json = false;
	const char *libs[32];
	int nlibs = 0;

	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--json")) {
			json = true;
		} else if (argv[i][0] != '-') {
			if (nlibs < 32)
				libs[nlibs++] = argv[i];
		} else {
			fprintf(stderr, "usage: npu-probe [--json] [LIBRARY...]\n");
			return 2;
		}
	}
	if (!nlibs)
		for (size_t i = 0; i < sizeof(lists) / sizeof(lists[0]); i++)
			libs[nlibs++] = lists[i].lib;

	int failed = 0;
	if (json)
		puts("{\n  \"probes\": [");
	for (int i = 0; i < nlibs; i++) {
		void *h = dlopen(libs[i], RTLD_NOW | RTLD_LOCAL);
		const char *err = h ? NULL : dlerror();
		const char *const *syms = syms_for(libs[i]);
		int found = 0, total = 0, missing = 0;
		if (h && syms) {
			for (const char *const *s = syms; *s; s++) {
				total++;
				if (dlsym(h, *s))
					found++;
				else
					missing++;
			}
		}
		if (!h)
			failed++;
		if (json) {
			printf("    {\"library\": \"%s\", \"loaded\": %s, "
			       "\"symbols_checked\": %d, \"symbols_found\": %d, "
			       "\"symbols_missing\": %d, \"error\": \"%s\"}%s\n",
			       libs[i], h ? "true" : "false", total, found,
			       missing, err ? err : "",
			       i + 1 < nlibs ? "," : "");
		} else {
			printf("%-52s %-10s %d/%d symbols%s%s\n",
			       libs[i], h ? "loaded" : "FAILED", found, total,
			       h ? "" : " error: ", err ? err : "");
		}
		if (h)
			dlclose(h);
	}
	if (json)
		puts("  ]\n}");
	return failed ? 1 : 0;
}
