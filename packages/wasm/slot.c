// One opaque Blood state handle per freestanding Wasm instance.
static unsigned long long state;
unsigned long long slot_get(void) { return state; }
void slot_set(unsigned long long handle) { state = handle; }

// Blood owns the backing buffers for the lifetime of each ABI borrow.
unsigned slot_address(const unsigned char *bytes, __SIZE_TYPE__ len) {
    (void)len;
    return (unsigned)(__UINTPTR_TYPE__)bytes;
}
