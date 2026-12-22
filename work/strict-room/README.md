# Rootbit local review protocol

This kit separates a reviewer from an independent developer. The included demo is a synthetic boundary exercise inspired by historical review. Its baseline already includes the historical PR and is a label for the demo only. It never builds that baseline. It cannot establish that previous code was independently written.

1. Record PR number, repository, full head, trusted pre-change baseline, signer evidence and reviewer identity in a maintainer-only ledger. Run the existing local-review on a trusted mirror with network disabled. Never execute external content. Keep review artifacts outside the development machine.
2. Have the review agent propose only numerical behavior. A maintainer independently sets the requirements and inspects all cases, including order and values for hidden payloads. Obtain approval of the exact SHA-256 separately from the packet. Never accept a digest or commit IDs from the packet as authority.
3. Recheck both commit IDs against trusted state. Run the filter below with those pins. Use only the canonical stdout after successful exit. Empty output or any failure stops the handoff. Record approval, packet hash and output hash. If the submission or baseline changes, discard the authorization.
4. Use a new agent with no inherited context on a separate environment containing only the approved pre-change export and canonical cases. Provide the maintainer specification separately. Grant no access to the review directory, incoming objects, remote, credentials, caches or network. If the host cannot provide separate access controls, defer production work.
5. Independently test the result against fresh maintainer cases, including rejection behavior, in a disposable offline machine. Record toolchain, artifact hashes and both agent identities. Require ordinary signed PR and CI checks. Never merge automatically.

Run from this directory on Linux with unprivileged user namespaces and system Python 3.10.

```sh
./isolate handoff --baseline "$BASE" --submission "$HEAD" --approved-sha256 "$APPROVAL" < packet.json
bash rehearsal
```

The packet schema is demonstrated in fixture.json. Only four categories and signed 64-bit numeric vectors are accepted. Unsupported behavior needs a separately reviewed schema. Do not encode code, text or binary artifacts in numbers. Hash pinning alone cannot authenticate a reviewer, validate a specification or prevent covert channels.

The runner mounts temporary read-only filesystems with no repository, network connectivity, credentials or proc filesystem. Each stage drops capabilities before executing its fixed local program. It shares the host kernel. Never use it to run PR code. Only the demonstration program and validator run here. The agent host itself needs separate controls.

For read-only history verification use a trusted local clone containing the pinned commits.

```sh
env -i PATH=/usr/bin:/bin HOME=/nonexistent GIT_CONFIG_NOSYSTEM=1 unshare -Urn python3 -ISB verify_history.py /path/to/trusted/clone
```
