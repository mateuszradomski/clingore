// Only the C library of Linux has it. `src/run/memory.blood` does nothing on macOS, but still has to link.
int mallopt(int option, int value) {
    (void)option;
    (void)value;
    return 0;
}
