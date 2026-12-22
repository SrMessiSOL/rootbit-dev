# Issue 4 private verification record

- Clean source c759c68010f536d2d1027ecfcca8976b90fb436e
- Issue snapshot d5f6ffe0c2752e8163ba728dcfcf0dab1a57fd604d266604c14da1d1a3a17c3b
- Approved packet 72d2f367c8e6c0208f635bc0be7ea9b5114c717287017f8d15be5430be3d82f1
- Reviewer VM 24139645-d70d-4a64-a24a-66427de9aead
- Implementation VMs 6d44e046-4d21-461d-b974-c9ad94a418a2 and 3c0d7050-e738-4466-9125-35deebce63c0
- VM transcript SHA-256 4025f284ec26099fa7dc9ad3090fde125d12c645eadf5c145ea62e62803c0bd3 and 4f6adb697f923a05f8abdf7dab828e16e6a24c84edbfdb1ff538855317ec6d54

The initial VM proposal failed static acceptance. Selected statements from two later independent runs were assembled on a clean export. The literal encoder remains unchanged. The original entry verifier was byte-identical in the clean export and private release branch before applying these statements. No external contribution was executed or merged.

The equivalence checker now matches two or three seeds with one 1–8 byte string followed by one or two account keys in the first four account registers. The new test covers literal width endpoints, key ordering and duplicates. Eight programs exercise 56 syscall and 46 descriptor length mutations. Separate trials rejected nine altered bump writes across three programs. The existing public key tests cover typed assignment, invalid sources and old-state semantics.

Each seed occupies one 16-byte pointer and length descriptor. Hash input includes the bump, program and domain. The fallback consumes only original inputs. The signed count includes the bump. This result is limited to the supported entry layout and modeled syscalls. It does not prove arbitrary seed expressions or the internals of Solana syscalls.

The financial ELF built after the change matches the measured digest d3889d9f88d834d3c17ea5a59b0c894c2a3c6f647f4f85f0b5f3fd64791e155f.
