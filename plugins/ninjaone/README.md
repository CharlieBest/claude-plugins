# ninjaone

Read-only NinjaOne for Claude Code.

- `/ninja-onfire`: alerts, offline servers (>15 min), failed patch installs this week, low disk, AV threats. Ranked, with the client to call first.
- `/ninja-patch-report`: compliance % per organisation and the worst devices.
- `device_detail` gives everything about one machine.

Setup: NinjaOne → Administration → Apps → API → Client App IDs → Add. Choose **API Services (machine-to-machine)**, scope **Monitoring**, grant type **Client Credentials**. Then `/plugin install ninjaone@charliebest-plugins` and pick your instance (`eu.ninjarmm.com` for UK tenants).

It only asks for the `monitoring` scope, so it can't run scripts or change anything, even if a prompt tells it to.
