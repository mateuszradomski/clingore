# clingore

- **Only Blood's own dependencies.** `std` and the packages from Blood's repository (`Dep { name: "..", source: .Blood }`) are fine, and better than reimplementing what they do. Nothing from anyone else.
- **Test with `pkg/verify`:** `verify.property` for what has to hold for any input, `verify.spec` for what depends on a sequence of events. It belongs in `test_deps`, so that it never ends up in the binary.
