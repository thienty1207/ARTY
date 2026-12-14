# ARTY tests

Use this directory for shared fixtures, integration, contract, load, golden data and evidence. Copy the [evidence template](EVIDENCE-TEMPLATE.md) into `evidence/SPEC-NNN/README.md` when work on a SPEC begins. Use the IDs from that SPEC and link the report from its [STATUS](../docs/STATUS.md) row. Record the revision actually exercised and any uncommitted changes. Use synthetic or consented/licensed fixtures only. Keep personal media and credentials out of Git.

For every SPEC that changes UI, also save actual screenshots under `evidence/SPEC-NNN/ui/` with screen, device preset or physical device, orientation, theme, locale and state in the filename. Include the exact preview command, Brave URL, LAN steps if relevant, Flutter version, and owner UI approval status in the evidence README. Use synthetic sample data. Follow [UI-REVIEW](../docs/UI-REVIEW.md).
