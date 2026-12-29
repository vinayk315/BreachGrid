# Original vision, July 2026

The full enterprise design, written when the project was called SENTINEL-X. It is kept as a source of ideas for later versions
and is **not** the current plan. Where it differs from [the plan](../../PLAN.md) or [the decisions](../../adr/README.md), those win.

| Document | Still useful for |
|---|---|
| [01 Software design](01_Software_Design_Document.md) | Product vision, personas, digital twin and 3D scene design |
| [02 UI and UX design bible](02_UI_UX_Design_Bible.md) | **In use:** colours, type, motion and screen states |
| [03 Database design](03_Database_Design_Document.md) | Entities for later modules |
| [04 API and WebSocket specification](04_API_WebSocket_Specification.md) | Future endpoints |
| [05 Front-end blueprint](05_Frontend_Engineering_Blueprint.md) | Component patterns |
| [06 Back-end blueprint](06_Backend_Engineering_Blueprint.md) | Alert, AI and plugin pipelines |
| [07 DevOps blueprint](07_DevOps_Infrastructure_Blueprint.md) | Deployment at larger scale |
| [08 Roadmap](08_Development_Roadmap.md) | Long-term feature order |

## Known conflicts

- The database design links each alert to one incident. The software design allows many. **v0.2 follows the
  software design.**
- The roadmap says documents 02, 03 and 05 were never written. They were, and they are here.
