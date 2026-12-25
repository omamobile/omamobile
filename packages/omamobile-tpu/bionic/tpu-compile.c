// SPDX-License-Identifier: MIT
// tpu-compile: compile a quantized TFLite model for the Edge TPU with the
// Google's compiler (libedgetpu_tflite_compiler.so), on the phone, CPU only. It
// calls the compiler's C API as Google's vendor service does.
//
// Run inside the vendor chroot (omamobile-tpu-compile does):
//   /vendor/bin/tpu-compile MODEL OUT [OPTIONS]
//
// The API (signature from the vendor service's call site and the compiler's
// own mmap):
//   int CompileTfliteFlatbuffer2(int model_fd, size_t model_size,
//                                const char *options, uint32_t options_size,
//                                uint32_t uid, int *out_fd,
//                                size_t *out_size, char **out_error);
// The model is passed as an open file descriptor: the compiler mmaps it
// (PROT_READ, MAP_SHARED). A successful call returns an owned output FD and
// its byte count. The graph (a DGC0 container) is written to OUT.
typedef unsigned long size_t;

extern void __libc_init(void *, void *, int (*)(int, char **, char **), void *);
extern long write(int, const void *, size_t);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern char *dlerror(void);
extern int dladdr(const void *, void *);
extern int open(const char *, int, ...);
extern int close(int);
extern int unlink(const char *);
extern long read(int, void *, size_t);
extern long lseek(int, long, int);
extern void *malloc(size_t);
extern void free(void *);
extern int mprotect(void *, size_t, int);
extern long syscall(long, ...);

#define RTLD_NOW 2

#include "sha256.h"

// bionic's crt is not in the vendor chroot; __libc_init does its job.
struct structors_array {
  void (**preinit_array)(void);
  size_t preinit_array_size;
  void (**init_array)(void);
  size_t init_array_size;
  void (**fini_array)(void);
  size_t fini_array_size;
};
struct structors_array structors;

__attribute__((naked)) void _start(void) {
  __asm__ volatile(
      "mov x0, sp\n"
      "mov x1, xzr\n"
      "adrp x2, main\n"
      "add x2, x2, :lo12:main\n"
      "adrp x3, structors\n"
      "add x3, x3, :lo12:structors\n"
      "bl __libc_init\n");
}

static void put(const char *s) {
  size_t n = 0;
  while (s[n]) n++;
  write(2, s, n);
}

static void putdec(long v) {
  char b[24];
  int i = 23, neg = v < 0;
  unsigned long u = neg ? (unsigned long)-v : (unsigned long)v;
  b[i--] = 0;
  do {
    b[i--] = '0' + u % 10;
    u /= 10;
  } while (u);
  if (neg) b[i--] = '-';
  put(&b[i + 1]);
}

static void clear_cache(void *start, void *end) {
  unsigned long ctr, dline, iline, p;
  __asm__ volatile("mrs %0, ctr_el0" : "=r"(ctr));
  dline = 4UL << ((ctr >> 16) & 0xf);
  iline = 4UL << (ctr & 0xf);
  for (p = (unsigned long)start & ~(dline - 1); p < (unsigned long)end; p += dline)
    __asm__ volatile("dc cvau, %0" ::"r"(p) : "memory");
  __asm__ volatile("dsb ish" ::: "memory");
  for (p = (unsigned long)start & ~(iline - 1); p < (unsigned long)end; p += iline)
    __asm__ volatile("ic ivau, %0" ::"r"(p) : "memory");
  __asm__ volatile("dsb ish" ::: "memory");
  __asm__ volatile("isb" ::: "memory");
}

static unsigned long filesize(const char *path) {
  int fd = open(path, 0);
  long n;

  if (fd < 0) return 0;
  n = lseek(fd, 0, 2);
  close(fd);
  return n > 0 ? (unsigned long)n : 0;
}

static int slurp(const char *path, char *buf, unsigned long size) {
  int fd = open(path, 0);
  unsigned long done = 0;

  if (fd < 0) return -1;
  while (done < size) {
    long n = read(fd, buf + done, size - done);

    if (n <= 0) break;
    done += n;
  }
  close(fd);
  return done == size ? 0 : -1;
}

/* Copy the compiler's output FD to OUT, if it holds a graph container. */
static int spill_output_fd(int fd, unsigned long size, const char *out_path) {
  unsigned long done = 0;
  char *buf;
  int out, rc = -1;

  if (size < 8 || size > (64UL << 20)) return -1;
  if (lseek(fd, 0, 0) != 0) return -1;
  buf = (char *)malloc(size);
  if (!buf) return -1;
  while (done < size) {
    long n = read(fd, buf + done, size - done);

    if (n <= 0) break;
    done += n;
  }
  if (done != size || buf[4] != 'D' || buf[5] != 'G' || buf[6] != 'C' ||
      buf[7] != '0')
    goto out;
  out = open(out_path, 0x241 /* O_WRONLY|O_CREAT|O_TRUNC */, 0644);
  if (out < 0) goto out;
  for (done = 0; done < size;) {
    long n = write(out, buf + done, size - done);

    if (n <= 0) break;
    done += n;
  }
  close(out);
  rc = done == size ? 0 : -1;
out:
  free(buf);
  return rc;
}

// The compiler asks the property service which SoC it runs on; the chroot has
// none. The executable exports this and the compiler's PLT binds to it.
int __system_property_get(const char *name, char *value) {
  static const char key[] = "ro.board.platform";
  static const char val[] = "gs201";
  int i = 0;

  while (key[i] && name[i] == key[i]) i++;
  if (key[i] || name[i]) {
    value[0] = 0;
    return 0;
  }
  for (i = 0; val[i]; i++) value[i] = val[i];
  value[i] = 0;
  return i;
}

/* The SHA-256 of a file as 64 hex digits; -1 if it cannot be read whole. */
static int file_sha256(const char *path, char out[65]) {
  static unsigned char buf[1 << 16];
  struct sha256 s;
  int fd = open(path, 0);
  long n;

  if (fd < 0) return -1;
  sha256_init(&s);
  while ((n = read(fd, buf, sizeof(buf))) > 0) sha256_update(&s, buf, (unsigned long)n);
  close(fd);
  if (n < 0) return -1;
  sha256_hex(&s, out);
  return 0;
}

/* Replace one instruction of the loaded compiler, if it is the expected one. */
static int patch_insn(unsigned char *base, unsigned long off, unsigned int want,
                      unsigned int neu) {
  unsigned int *slot = (unsigned int *)(base + off);
  unsigned long page = (unsigned long)slot & ~4095UL;

  if (*slot != want) return -1;
  if (mprotect((void *)page, 4096, 7) != 0) return -1;
  *slot = neu;
  clear_cache((char *)slot, (char *)slot + 4);
  mprotect((void *)page, 4096, 5);
  return 0;
}

// The compiler's tracing/ASHMEM helper prefers libcutils' legacy
// ashmem_create_region, which opens /dev/ashmem: mainline has no such device.
// Export memfd-backed versions so its dlsym(RTLD_DEFAULT) search finds these
// instead (build with -Wl,--export-dynamic).
static int memfd_region(const char *name, size_t size) {
  long fd = syscall(279, name, 1 /* MFD_CLOEXEC */);

  if (fd < 0) return -1;
  if (size && syscall(46 /* ftruncate */, (int)fd, (long)size) != 0) {
    close((int)fd);
    return -1;
  }
  return (int)fd;
}

__attribute__((visibility("default"), used))
int ashmem_create_region(const char *name, size_t size) {
  return memfd_region(name, size);
}

__attribute__((visibility("default"), used))
int ASharedMemory_create(const char *name, size_t size) {
  return memfd_region(name, size);
}

__attribute__((visibility("default"), used))
int ashmem_get_size_region(int fd) {
  return (int)lseek(fd, 0, 2);
}

__attribute__((visibility("default"), used))
int ashmem_pin_region(int fd, size_t offset, size_t len) {
  (void)fd;
  (void)offset;
  (void)len;
  return 0;
}

__attribute__((visibility("default"), used))
int ashmem_unpin_region(int fd, size_t offset, size_t len) {
  (void)fd;
  (void)offset;
  (void)len;
  return 0;
}

typedef int (*compile_fn)(int, unsigned long, const char *, unsigned,
                          unsigned, int *, unsigned long *, char **);

struct dl_info {
  const char *dli_fname;
  void *dli_fbase;
  const char *dli_sname;
  void *dli_saddr;
};

// The compiler asks its static DirectoryRegistry for a config by the runtime
// version, in two places: the cache key (ldr w20, [x0, #...]) and the config
// itself (ldr w0, [x21, #0x8]). A plain TFLite model carries no version, so
// both ask for v1 and miss; these builds ship only the janeiro config
// (v5_config), selected by version 14. Load 14 in both places (mov w20, #14;
// mov w0, #14). One row per validated factory build (tools/tpu-provision),
// found by the SHA-256 of the library file, which is checked before the
// library is loaded: any other library is refused, never patched. Once it is
// loaded, CompileTfliteFlatbuffer2 must lie at the row's offset and the two
// original instructions must be in place before anything is written.
//
// How the offsets were found, per build: the library's dynamic symbol table
// gives CompileTfliteFlatbuffer2's offset (entry). Disassembling the owner's
// own copy of the library (llvm-objdump -d, from that offset) and following the
// calls from there to the two DirectoryRegistry lookups (the ones whose error
// path names a missing config version) gives the two instructions that load
// the version they are asked for: the key's load and the config's. Their file
// offsets and original words are the rest of the row, and sha256sum of that
// file is its key. Only these numbers come from the library; none of its code
// is copied here, and the two replacement instructions are our own.
static const struct compiler_build {
  const char *build;
  const char *sha256; /* of libedgetpu_tflite_compiler.so */
  unsigned long entry;
  unsigned long key_off;
  unsigned int key_insn;
  unsigned long config_off;
  unsigned int config_insn;
} builds[] = {
    {"CP4A.261105.040.A1", "3b12d70598cb4e1dd6e9d555845c3569ab9856d002b23682ab6f056c4df6f80c",
     0x7f542c, 0x7f5cac, 0xb9404814 /* ldr w20, [x0, #0x48] */,
     0x801984, 0xb9400aa0},
    {"CP2A.260705.006", "a302ab50ea03acc3ad9f7df624360669537c8bcf188bf186abe48cf3c5521c2f",
     0xc0871c, 0xc08f98, 0xb9405014 /* ldr w20, [x0, #0x50] */,
     0xc14cc0, 0xb9400aa0},
};

#define COMPILER "/vendor/lib64/libedgetpu_tflite_compiler.so"
#define MOV_W20_14 0x528001d4
#define MOV_W0_14 0x528001c0

int main(int argc, char **argv) {
  unsigned long model_size, opt_size = 0, out_size = 0;
  int model_fd, out_fd = -1, rc;
  char *opts = 0, *err = 0, sum[65];
  unsigned char *base;
  const struct compiler_build *b;
  struct dl_info info;
  compile_fn compile;
  void *h;

  if (argc < 3 || argc > 4) {
    put("usage: tpu-compile MODEL OUT [OPTIONS]\n");
    return 2;
  }
  model_size = filesize(argv[1]);
  model_fd = model_size ? open(argv[1], 0) : -1;
  if (model_fd < 0) {
    put("error: cannot read the model\n");
    return 1;
  }
  if (argc > 3 && (opt_size = filesize(argv[3]))) {
    opts = (char *)malloc(opt_size);
    if (!opts || slurp(argv[3], opts, opt_size)) {
      put("error: cannot read the options\n");
      return 1;
    }
  }
  if (!opts) {
    opts = (char *)malloc(1);
    opt_size = 0;
  }

  // The version patch (above builds[]): only for a library whose hash is in
  // builds[], checked before it is loaded.
  if (file_sha256(COMPILER, sum)) {
    put("error: cannot read " COMPILER "\n");
    return 1;
  }
  for (b = builds; b < builds + sizeof(builds) / sizeof(builds[0]); b++) {
    int i = 0;

    while (i < 64 && sum[i] == b->sha256[i]) i++;
    if (i == 64) break;
  }
  if (b == builds + sizeof(builds) / sizeof(builds[0])) {
    put("error: not a validated compiler build (sha256 ");
    put(sum);
    put(")\n");
    return 1;
  }

  h = dlopen(COMPILER, RTLD_NOW);
  if (!h) {
    put("error: dlopen: ");
    put(dlerror() ? dlerror() : "?");
    put("\n");
    return 1;
  }
  compile = (compile_fn)dlsym(h, "CompileTfliteFlatbuffer2");
  if (!compile) {
    put("error: the compiler lacks CompileTfliteFlatbuffer2\n");
    return 1;
  }

  if (!dladdr((void *)compile, &info)) {
    put("error: cannot locate the compiler in memory\n");
    return 1;
  }
  base = (unsigned char *)info.dli_fbase;
  if ((unsigned char *)compile - base != (long)b->entry ||
      *(unsigned int *)(base + b->key_off) != b->key_insn ||
      *(unsigned int *)(base + b->config_off) != b->config_insn ||
      patch_insn(base, b->key_off, b->key_insn, MOV_W20_14) ||
      patch_insn(base, b->config_off, b->config_insn, MOV_W0_14)) {
    put("error: not a validated compiler build (version patch)\n");
    return 1;
  }

  // The compiler caches by uid, not by model. Drop the cache entry and its
  // checksum so this run cannot reuse another model's graph.
  unlink("/data/vendor/edgetpu/cache/_1000");
  unlink("/data/vendor/edgetpu/cache/_1000_checksum");

  rc = compile(model_fd, model_size, opts, (unsigned)opt_size, 1000, &out_fd,
               &out_size, &err);
  if (rc && err) {
    put("error: ");
    put(err);
    put("\n");
  }
  if (rc == 0 && (out_fd < 0 || spill_output_fd(out_fd, out_size, argv[2]))) {
    put("error: the compiler returned no graph\n");
    rc = 1;
  }
  if (rc == 0) {
    put("wrote ");
    put(argv[2]);
    put(" (");
    putdec((long)out_size);
    put(" bytes)\n");
  } else {
    put("compile failed: ");
    putdec(rc);
    put("\n");
  }
  if (out_fd >= 0) close(out_fd);
  free(err);
  close(model_fd);
  free(opts);
  return rc ? 1 : 0;
}
