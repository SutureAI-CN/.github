<p align="center">
  <img src="./assets/logo.svg" alt="SutureAI" width="260" />
</p>

<p align="center">
  <strong>Automated, explainable assessment for medical students practising surgical skills.</strong><br/>
  面向医学生外科缝合训练的自动化、可解释技能评估平台
</p>

<p align="center">
  <em>Pre-incubated at X3 Co-Venture / Innovation Factory, Xi'an Jiaotong-Liverpool University (XJTLU)</em>
</p>

---

### What We Build

Medical students practising basic surgical suturing rarely receive timely, structured feedback outside limited lab hours. **SutureAI** closes that practice loop:

1. **Record & Upload** — Students upload practice videos from standard suturing training sessions.
2. **Explainable Assessment** — Our scoring pipeline identifies procedure phases, key events, and deductions linked directly to exact video timestamps.
3. **Human-in-the-Loop Review** — Instructors review cohorts at a glance, adjust scores, and resolve student appeals directly against the corresponding video clips.

---

### Open Repositories

| Repository | Role | Stack |
| :--- | :--- | :--- |
| [**`platform`**](https://github.com/SutureAI-CN/platform) | End-to-end training, report, appeal, and instructor review platform | React · Vite · FastAPI · SQLite |
| [**`scoring`**](https://github.com/SutureAI-CN/scoring) | Automated video analysis, phase segmentation, and multi-dimensional scoring API | Python · FastAPI · VLM / CV |
| [**`website`**](https://github.com/SutureAI-CN/website) | Official project homepage, progress updates, and interactive widgets | React · FastAPI · Docker |

---

### Current Focus

- **Platform MVP**: End-to-end student training flow, timestamp-linked reports, appeal workflow, instructor cohort dashboard, and archival PDF export.
- **Scoring & Validation**: VLM-based temporal phase segmentation and five-dimensional suturing assessment validated on benchmark practice recordings.

---

### Contributing & Team Onboarding

New team members and collaborators do **not** need to start with core feature coding — please read our Chinese horizontal task guide ([`CONTRIBUTING.md`](https://github.com/SutureAI-CN/.github/blob/main/CONTRIBUTING.md)) to claim project walkthroughs, literature/dataset research, black-box scoring verification, and structured Issue reporting tasks.

---

### Contact

- **Email**: [ancore.fghn.13@gmail.com](mailto:ancore.fghn.13@gmail.com)
- **Affiliation**: AIAT · X3 Co-Venture, Xi'an Jiaotong-Liverpool University (XJTLU)
