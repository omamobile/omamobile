// SPDX-License-Identifier: MIT
// tpu-server: the Edge TPU inference server omamobile-tpu runs in the TPU's
// chroot (/vendor/bin/tpu-server). It registers one compiled graph with
// Google's runtime (libedgetpu_util.so) and answers requests on fd 3 and 4,
// little-endian:
//   hello   "TPUS" u32 version(1) u32 input_bytes u32 n_outputs
//           u32 output_bytes[n_outputs]
//   request "TREQ" u64 seq u32 length, then the input bytes
//   reply   "TRSP" u64 seq i32 status u32 device_us, then (status 0) every
//           output tensor in order
//
//   tpu-server GRAPH         (TPU_POWER_STATE 3..7, default 7; TPU_IDLE_MS,
//                            default 1000; TPU_SERVE_VERBOSE)
//
// The runtime exports a C API (DarwinnDelegate_*, DarwinnApi2_*); the
// prototypes below are the ones the phone's Janeiro build uses, checked
// against the library's disassembly. The server is freestanding on purpose:
// it builds with clang alone (bionic/Makefile), against stubs of bionic's
// libraries and of the runtime (generated from the declarations below), so it
// names Google's libraries without including any of their code.
typedef unsigned long size_t;

extern void __libc_init(void *, void *, int (*)(int, char **, char **), void *);
extern int open(const char *, int, ...);
extern long read(int, void *, size_t);
extern long lseek(int, long, int);
extern int close(int);
extern long write(int, const void *, size_t);
extern void *malloc(size_t);
extern long syscall(long, ...);
extern char *getenv(const char *);
extern int atoi(const char *);
extern int mallopt(int, int);
extern unsigned long strtoul(const char *, char **, int);
extern void *memcpy(void *, const void *, size_t);
extern int memcmp(const void *, const void *, size_t);
extern int clock_gettime(int, void *);

#define TENSOR_MAX 8

/* AllocateBuffer returns an opaque pointer to a native shared_ptr, not an
   inline shared_ptr (libedgetpu_util.so 0xf26c0-0xf26e8). */
typedef void DarwinnApi2Buffer;

extern long DarwinnDelegate_CreateVirtualDevice(int, int, int, int,
                                                const char *const *, int,
                                                void **);
extern long DarwinnDelegate_GetDefaultDeviceSpec(int *, char *, int *, int *,
                                                 const char ***, int *);
extern void *DarwinnDelegate_EdgeTpuDevice_GetVirtualDevice(void *);
extern void *DarwinnApi2_VirtualDevice_GetBufferFactory(void *);
extern long DarwinnApi2_BufferFactory_GetSupportedOptions(void *, void ***,
                                                          int *);
extern void DarwinnApi2_BufferFactory_FreeSupportedOptions(void **);
/* util's MemoryOptions is {u32 location, u8 coherent, u8 cached, u8 replicated}
   (util 0xf7d5c-0xf7d74). */
extern int DarwinnApi2_MemoryOptions_IsReplicated(void *);
extern int DarwinnApi2_MemoryOptions_IsCoherent(void *);
extern void DarwinnApi2_MemoryOptions_Free(void *);
extern void *DarwinnApi2_AllocateBufferOptions(int, int);
extern void DarwinnApi2_BufferOptions_Free(void *);
/* AllocateBuffer forwards (memory options, buffer options, size) to
   driver2::BufferFactory, which allocates from the MemoryOptions' allocator.
   Buffer CopyTo/CopyFrom are memcpy of (size) bytes at (offset). */
extern long DarwinnApi2_BufferFactory_AllocateBuffer(void *factory,
                                                     void *memory_options,
                                                     void *buffer_options,
                                                     size_t size,
                                                     DarwinnApi2Buffer **);
extern long DarwinnApi2_Buffer_CopyFrom(DarwinnApi2Buffer *, const void *,
                                        size_t size, size_t offset);
extern long DarwinnApi2_Buffer_CopyTo(DarwinnApi2Buffer *, void *, size_t size,
                                      size_t offset);
/* Buffer::MapToDevice(): a request with unmapped buffers fails "Buffer not
   mapped to device". */
extern long DarwinnApi2_Buffer_MapToDevice(DarwinnApi2Buffer *);
extern void DarwinnApi2_Buffer_Free(DarwinnApi2Buffer *);
extern long DarwinnApi2_VirtualDevice_CreateInferenceRequest(void *, void *,
                                                             void **);
extern long DarwinnApi2_InferenceRequest_SetPowerState(void *, int);
extern long DarwinnApi2_InferenceRequest_AddInput(void *, int,
                                                  DarwinnApi2Buffer *);
extern long DarwinnApi2_InferenceRequest_AddOutput(void *, int,
                                                   DarwinnApi2Buffer *);
extern void DarwinnApi2_InferenceRequest_Free(void *);
extern long DarwinnApi2_VirtualDevice_Submit(void *, void *);
extern long DarwinnApi2_Request_Wait(void *);
/* The first integer is num_interpreters; zero is rejected. */
extern long DarwinnApi2_VirtualDevice_RegisterGraphByBuffer(
    void *, DarwinnApi2Buffer *, DarwinnApi2Buffer *, int, int, void **);
/* status (graph, index, TensorInfo **out) */
extern long DarwinnApi2_Graph_GetInputTensor(void *, int, void **);
extern long DarwinnApi2_Graph_GetOutputTensor(void *, int, void **);
extern int DarwinnApi2_Graph_NumInputTensors(void *);
extern int DarwinnApi2_Graph_NumOutputTensors(void *);
extern size_t DarwinnApi2_TensorInfo_SizeBytes(void *);
extern char *DarwinnApi2_TensorInfo_Name(void *);
extern void DarwinnApi2_TensorInfo_FreeName(char *);
extern int *DarwinnApi2_TensorInfo_GetTensorShape(void *, int *);
extern void DarwinnApi2_TensorInfo_FreeTensorShape(int *);
extern int DarwinnApi2_TensorInfo_GetTensorDataType(void *);

// The runtime picks the chip family from ro.board.platform. A chroot has no
// Android property service, so answer that one property here; the executable
// exports it and the vendor library's PLT binds to this definition.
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

// bionic's crt is not in the vendor chroot; __libc_init does its job. It
// dereferences the structors array without a null check, so pass a zeroed one.
struct structors_array {
  void (**preinit_array)(void);
  size_t preinit_array_size;
  void (**init_array)(void);
  size_t init_array_size;
  void (**fini_array)(void);
  size_t fini_array_size;
};
struct structors_array structors;

#ifndef EDGETPU_RUN_HOST_TEST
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
#endif

/* The log (fd 1, the launcher's log file). */
static void put(const char *s) {
  size_t n = 0;
  while (s[n]) n++;
  write(1, s, n);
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

static void status(const char *what, long st) {
  put(what);
  put(": ");
  putdec(st);
  put("\n");
}

static int read_file(const char *path, void **buf, unsigned long *len) {
  int fd = open(path, 0);
  long sz;
  void *p;

  if (fd < 0) return -1;
  sz = lseek(fd, 0, 2);
  lseek(fd, 0, 0);
  if (sz <= 0) {
    close(fd);
    return -2;
  }
  p = malloc((size_t)sz);
  if (!p || read(fd, p, (size_t)sz) != sz) {
    close(fd);
    return -3;
  }
  close(fd);
  *buf = p;
  *len = (unsigned long)sz;
  return 0;
}

static int read_full(int fd, void *p, size_t n) {
  char *c = p;

  while (n) {
    long r = read(fd, c, n);
    if (r <= 0) return -1;
    c += r;
    n -= (size_t)r;
  }
  return 0;
}

static int write_full(int fd, const void *p, size_t n) {
  const char *c = p;

  while (n) {
    long w = write(fd, c, n);
    if (w <= 0) return -1;
    c += w;
    n -= (size_t)w;
  }
  return 0;
}

static void le32(unsigned char *b, unsigned v) {
  b[0] = (unsigned char)v;
  b[1] = (unsigned char)(v >> 8);
  b[2] = (unsigned char)(v >> 16);
  b[3] = (unsigned char)(v >> 24);
}

static unsigned rd32(const unsigned char *b) {
  return b[0] | (unsigned)b[1] << 8 | (unsigned)b[2] << 16 | (unsigned)b[3] << 24;
}

static long now_us(void) {
  long ts[2] = {0, 0};

  clock_gettime(1 /* CLOCK_MONOTONIC */, ts);
  return ts[0] * 1000000L + ts[1] / 1000L;
}

static void *graph_tensor(void *graph, int output, int index) {
  void *ti = 0;
  long st = output ? DarwinnApi2_Graph_GetOutputTensor(graph, index, &ti)
                   : DarwinnApi2_Graph_GetInputTensor(graph, index, &ti);
  return st ? 0 : ti;
}

static void describe_tensor(const char *kind, int i, void *ti) {
  char *name = DarwinnApi2_TensorInfo_Name(ti);
  int n = 0, k;
  int *shape = DarwinnApi2_TensorInfo_GetTensorShape(ti, &n);

  put(kind);
  putdec(i);
  put(": ");
  put(name ? name : "?");
  put(" bytes ");
  putdec((long)DarwinnApi2_TensorInfo_SizeBytes(ti));
  put(" type ");
  putdec(DarwinnApi2_TensorInfo_GetTensorDataType(ti));
  put(" shape [");
  for (k = 0; shape && k < n; k++) {
    putdec(shape[k]);
    put(k + 1 < n ? "," : "");
  }
  put("]\n");
  if (shape) DarwinnApi2_TensorInfo_FreeTensorShape(shape);
  if (name) DarwinnApi2_TensorInfo_FreeName(name);
}

/* The memory option for every buffer: a replicated one if the device offers
   it (multi-cluster parts), else a coherent one, else the first. A Janeiro
   device offers no replicated option. */
static void *pick_memory(void **supported, int count) {
  void *pick = 0, *coherent = 0;
  int i;

  for (i = 0; i < count; i++) {
    if (!pick && DarwinnApi2_MemoryOptions_IsReplicated(supported[i]))
      pick = supported[i];
    if (!coherent && DarwinnApi2_MemoryOptions_IsCoherent(supported[i]))
      coherent = supported[i];
  }
  if (!pick) pick = coherent;
  if (!pick && count > 0) pick = supported[0];
  return pick;
}

/* Register a compiled graph from a runtime buffer. Buffer options must not be
   NULL: AllocateBuffer faults on them. */
static int register_graph(void *vd, const void *model, size_t model_len,
                          void **graph_out) {
  DarwinnApi2Buffer *buffer = 0;
  void *factory, *memory, *buffer_options = 0, *graph = 0;
  void **supported = 0;
  int count = 0, i, rc = 1;
  long st;

  factory = DarwinnApi2_VirtualDevice_GetBufferFactory(vd);
  if (!factory) {
    put("register: no buffer factory\n");
    goto out;
  }
  st = DarwinnApi2_BufferFactory_GetSupportedOptions(factory, &supported,
                                                     &count);
  if (st) {
    status("register: get memory options", st);
    goto out;
  }
  memory = pick_memory(supported, count);
  buffer_options = DarwinnApi2_AllocateBufferOptions(1, -1);
  if (!memory || !buffer_options) {
    put("register: no memory or buffer options\n");
    goto out;
  }
  st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory, buffer_options,
                                                model_len, &buffer);
  if (!st && buffer) st = DarwinnApi2_Buffer_CopyFrom(buffer, model, model_len, 0);
  if (!st && buffer)
    st = DarwinnApi2_VirtualDevice_RegisterGraphByBuffer(vd, buffer, 0, 1, 0,
                                                         &graph);
  if (st || !graph) {
    status("register: graph", st ? st : 1);
    goto out;
  }
  *graph_out = graph;
  rc = 0;

out:
  if (buffer) DarwinnApi2_Buffer_Free(buffer);
  if (buffer_options) DarwinnApi2_BufferOptions_Free(buffer_options);
  if (supported) {
    for (i = 0; i < count; i++) DarwinnApi2_MemoryOptions_Free(supported[i]);
    DarwinnApi2_BufferFactory_FreeSupportedOptions(supported);
  }
  return rc;
}

/* Google's own clients keep the TPU powered through a short inactivity window
   (libedgetpu_util's TimedWakeLockManager: a wakelock taken at submission and
   released only when no request has come for the timeout). The runtime here
   drops its wakelock after every request, so a stream of frames would power
   the block up and down for each one (about 60 ms each on gs201). The server
   holds a wakelock of its own over a separate fd while requests keep coming
   and releases it after TPU_IDLE_MS (default 1000; 0 turns it off). A
   separate fd leaves the runtime's own wakelock and firmware context alone. */
static int keep_fd = -1, keep_held;
static long keep_ms = 1000;

static void keep_open(void) {
  const char *e = getenv("TPU_IDLE_MS");

  if (e) keep_ms = (long)strtoul(e, 0, 10);
  if (keep_ms <= 0) return;
  keep_fd = (int)syscall(56, -100, "/dev/janeiro", 2, 0); /* openat O_RDWR */
  if (keep_fd < 0) keep_fd = (int)syscall(56, -100, "/dev/edgetpu", 2, 0);
}

static void keep_acquire(void) {
  if (keep_fd < 0 || keep_held) return;
  if (syscall(29, keep_fd, 0xed1a, 0) == 0) keep_held = 1; /* ACQUIRE_WAKE_LOCK */
}

static void keep_release(void) {
  if (!keep_held) return;
  syscall(29, keep_fd, 0xed19, 0); /* RELEASE_WAKE_LOCK */
  keep_held = 0;
}

/* 1 when fd has data (or an error read_full will report), 0 after keep_ms idle. */
static int keep_wait(int fd) {
  struct { int fd; short events, revents; } p = {fd, 1 /* POLLIN */, 0};
  struct { long sec, nsec; } ts = {keep_ms / 1000, (keep_ms % 1000) * 1000000};

  return syscall(73, &p, 1, &ts, 0, 0) != 0; /* ppoll */
}

static int serve(void *vd, void *graph) {
  DarwinnApi2Buffer *in = 0, *out[TENSOR_MAX] = {0};
  unsigned char *host = 0, *fill = 0, *frame = 0, hdr[16 + 4 * TENSOR_MAX];
  size_t in_sz, out_sz[TENSOR_MAX], fill_sz = 0, host_sz = 0, off;
  void *factory, *request = 0, *memory, *buffer_options = 0, **supported = 0;
  int ni, no, i, j, count = 0, nreq = 0, verbose = !!getenv("TPU_SERVE_VERBOSE");
  long st = 1, t;
  /*
   * The runtime's power state for each request (TPU_POWER_STATE). The
   * firmware picks the TPU clock from it; without one it stays at the lowest
   * (226 MHz). Measured on gs201: 3 and 4 run at 226 MHz, 5 at 712 MHz,
   * 6 higher, 7 at nominal (1066 MHz, Janeiro's highest); 0-2 are refused and
   * 8 (overdrive, not on Janeiro) falls back to 226 MHz. The thermal policy
   * still caps the clock.
   */
  const char *ps_env = getenv("TPU_POWER_STATE");
  int pstate = ps_env ? atoi(ps_env) : 7;

  if (pstate < 3 || pstate > 7) {
    put("serve: TPU_POWER_STATE must be 3..7\n");
    return 1;
  }

  ni = DarwinnApi2_Graph_NumInputTensors(graph);
  no = DarwinnApi2_Graph_NumOutputTensors(graph);
  if (ni != 1 || no < 1 || no > TENSOR_MAX) {
    put("serve: need one input and 1..8 outputs\n");
    return 1;
  }
  {
    void *ti = graph_tensor(graph, 0, 0);
    if (!ti) return 1;
    describe_tensor("input ", 0, ti);
    in_sz = DarwinnApi2_TensorInfo_SizeBytes(ti);
  }
  for (j = 0; j < no; j++) {
    void *ti = graph_tensor(graph, 1, j);
    if (!ti) return 1;
    describe_tensor("output ", j, ti);
    out_sz[j] = DarwinnApi2_TensorInfo_SizeBytes(ti);
    if (out_sz[j] > fill_sz) fill_sz = out_sz[j];
    host_sz += out_sz[j];
  }
  fill = malloc(fill_sz);
  host = malloc(host_sz);
  frame = malloc(in_sz);
  if (!fill || !host || !frame) return 1;
  /* Outputs are prefilled with a pattern before each request, so a request
     that writes nothing cannot return the previous request's results. */
  for (i = 0; i < (int)fill_sz; i++) fill[i] = 0xaa;

  factory = DarwinnApi2_VirtualDevice_GetBufferFactory(vd);
  st = DarwinnApi2_BufferFactory_GetSupportedOptions(factory, &supported, &count);
  if (st) {
    status("serve: get memory options", st);
    goto out;
  }
  memory = pick_memory(supported, count);
  st = 1;
  if (!memory) goto out;
  buffer_options = DarwinnApi2_AllocateBufferOptions(1, -1);
  if (!buffer_options) goto out;
  st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory, buffer_options,
                                                in_sz, &in);
  if (st || !in) goto fail_alloc;
  for (j = 0; j < no; j++) {
    st = DarwinnApi2_BufferFactory_AllocateBuffer(factory, memory,
                                                  buffer_options, out_sz[j],
                                                  &out[j]);
    if (st || !out[j]) goto fail_alloc;
  }
  st = DarwinnApi2_Buffer_MapToDevice(in);
  for (j = 0; !st && j < no; j++) st = DarwinnApi2_Buffer_MapToDevice(out[j]);
  if (st) {
    status("serve: map buffers", st);
    goto out;
  }

  memcpy(hdr, "TPUS", 4);
  le32(hdr + 4, 1);
  le32(hdr + 8, (unsigned)in_sz);
  le32(hdr + 12, (unsigned)no);
  for (j = 0; j < no; j++) le32(hdr + 16 + 4 * j, (unsigned)out_sz[j]);
  if (write_full(4, hdr, 16 + 4 * (size_t)no)) {
    put("serve: cannot write hello\n");
    st = 1;
    goto out;
  }
  put("serve: ready\n");
  keep_open();

  for (;;) {
    unsigned char rq[16], rs[20];
    unsigned len;

    if (keep_held && !keep_wait(3)) keep_release();
    if (read_full(3, rq, 16)) {
      put("serve: end of requests after ");
      putdec(nreq);
      put("\n");
      st = 0;
      break;
    }
    if (memcmp(rq, "TREQ", 4)) {
      put("serve: bad request magic\n");
      st = 1;
      break;
    }
    len = rd32(rq + 12);
    memcpy(rs, "TRSP", 4);
    memcpy(rs + 4, rq + 4, 8);
    if (len != in_sz) {
      /* drain the payload so the stream stays framed */
      while (len) {
        unsigned k = len > in_sz ? (unsigned)in_sz : len;
        if (read_full(3, frame, k)) break;
        len -= k;
      }
      le32(rs + 12, (unsigned)-22);
      le32(rs + 16, 0);
      if (write_full(4, rs, 20)) break;
      continue;
    }
    if (read_full(3, frame, in_sz)) {
      put("serve: short request\n");
      st = 1;
      break;
    }
    st = DarwinnApi2_Buffer_CopyFrom(in, frame, in_sz, 0);
    for (j = 0; !st && j < no; j++)
      st = DarwinnApi2_Buffer_CopyFrom(out[j], fill, out_sz[j], 0);
    if (!st) {
      st = DarwinnApi2_VirtualDevice_CreateInferenceRequest(vd, graph, &request);
      if (!st && !request) st = 1;
    }
    if (!st) st = DarwinnApi2_InferenceRequest_AddInput(request, 0, in);
    for (j = 0; !st && j < no; j++)
      st = DarwinnApi2_InferenceRequest_AddOutput(request, j, out[j]);
    if (!st) st = DarwinnApi2_InferenceRequest_SetPowerState(request, pstate);
    keep_acquire();
    t = now_us();
    if (!st) st = DarwinnApi2_VirtualDevice_Submit(vd, request);
    if (!st) st = DarwinnApi2_Request_Wait(request);
    t = now_us() - t;
    if (request) {
      DarwinnApi2_InferenceRequest_Free(request);
      request = 0;
    }
    for (j = 0, off = 0; !st && j < no; off += out_sz[j], j++)
      st = DarwinnApi2_Buffer_CopyTo(out[j], host + off, out_sz[j], 0);
    le32(rs + 12, (unsigned)(st ? (st > 0 ? st : -st) : 0));
    le32(rs + 16, (unsigned)t);
    if (write_full(4, rs, 20) || (!st && write_full(4, host, host_sz))) {
      put("serve: reply write failed\n");
      st = 1;
      break;
    }
    if (st) {
      status("serve: request failed", st);
      break;
    }
    if (verbose) {
      put("serve: request ");
      putdec(nreq);
      put(" device us ");
      putdec(t);
      put("\n");
    }
    nreq++;
  }

out:
  if (request) DarwinnApi2_InferenceRequest_Free(request);
  for (j = 0; j < TENSOR_MAX; j++)
    if (out[j]) DarwinnApi2_Buffer_Free(out[j]);
  if (in) DarwinnApi2_Buffer_Free(in);
  if (buffer_options) DarwinnApi2_BufferOptions_Free(buffer_options);
  if (supported) {
    for (i = 0; i < count; i++) DarwinnApi2_MemoryOptions_Free(supported[i]);
    DarwinnApi2_BufferFactory_FreeSupportedOptions(supported);
  }
  return st ? 1 : 0;

fail_alloc:
  status("serve: allocate", st);
  st = 1;
  goto out;
}

int main(int argc, char **argv) {
  void *dev = 0, *vd, *graph = 0, *model;
  unsigned long size;
  const char **dpaths = 0;
  int sa0 = 0, sa2 = 0, sa3 = 0, sa5 = 0;
  char sa1 = 0;
  long st;

  /* bionic heap pointer tagging (TBI) off (M_BIONIC_SET_HEAP_TAGGING_LEVEL,
     M_HEAP_TAGGING_LEVEL_NONE): the runtime hands some heap pointers back to
     free() without their tag, which aborts the process with tagging on. */
  mallopt(-204, 0);

  if (argc != 2) {
    put("usage: tpu-server GRAPH (requests on fd 3, replies on fd 4)\n");
    return 2;
  }
  if (read_file(argv[1], &model, &size)) {
    put("cannot read ");
    put(argv[1]);
    put("\n");
    return 2;
  }

  /* The runtime's own default device spec: platform, flags, die index,
     priority and the device paths it parses for the chip count. */
  st = DarwinnDelegate_GetDefaultDeviceSpec(&sa0, &sa1, &sa2, &sa3, &dpaths,
                                            &sa5);
  if (st) {
    status("default device spec", st);
    return 1;
  }
  /* A failed create releases the runtime's firmware wakelock, and the next
     attempt starts the firmware setup over. */
  for (int attempt = 1; attempt <= 3 && !dev; attempt++) {
    st = DarwinnDelegate_CreateVirtualDevice(sa0, sa1, sa2, sa3, dpaths, sa5,
                                             &dev);
    if (st) status("create device", st);
  }
  if (!dev) return 1;
  vd = DarwinnDelegate_EdgeTpuDevice_GetVirtualDevice(dev);
  if (!vd) {
    put("no virtual device\n");
    return 1;
  }
  if (register_graph(vd, model, (size_t)size, &graph)) return 1;
  return serve(vd, graph);
}
