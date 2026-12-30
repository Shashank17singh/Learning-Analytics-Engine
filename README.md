<div align="center">

# Learning Analytics Engine - AI Exam & Telemetry Platform

**A student assessment platform that generates exams with AI, tracks behavior telemetry, and runs statistical analysis and predictive modeling**

![Python](https://img.shields.io/badge/Python-Analytics-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-PostgreSQL-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
![Multi-LLM](https://img.shields.io/badge/Multi--LLM-Gemini%20%2F%20Groq-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-Web%20App-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)

</div>

---

![Learning Analytics Engine System Architecture](Learning-Analytics-Engine.jpg)

> **Live Deployments:**
> * **Interactive Streamlit App:** [learning-analytics-engine.streamlit.app](https://learning-analytics-engine.streamlit.app/)
>
> [Try the Learning Analytics guest demo](https://learning-analytics-engine.streamlit.app/?demo=1). Explore sample cohort results and answer a practice question without signing in.

---

## Verified scope and validation

- **Functional / data scope:** The [company practice catalogue](company_practice.py) defines **13 company profiles** and 6 company-practice modes; [daily practice](daily_practice.py) covers 4 aptitude skills with a local question bank. These are authored practice profiles, not actual employer papers.
- **Automated validation:** 154 pytest tests passed ([GitHub Actions run, 2026-12-24](https://github.com/Shashank17singh/Learning-Analytics-Engine/actions/runs/51567330097), commit `2fcec6c`). No measured statement or branch coverage percentage was verified.
- **Measurement limits:** Learner records depend on the deployment and user activity. No real student population size, predictive accuracy, or production request-capacity number is claimed.

## Overview

The **Learning Analytics Engine** combines real-time exam delivery with educational data science and generative AI. Students participate in adaptive, syllabus-grounded quizzes while administrators monitor cohort mastery through descriptive statistics, psychometric telemetry, and machine learning models.

Google Gemini, OpenAI, Groq or Anthropic can generate questions from a selected topic or text extracted from a PDF. The app stores assessment results and section summaries in PostgreSQL.

---

## Architecture Overview

```mermaid
graph TD
    subgraph "Generative AI / LLM Layer"
    I[Gemini / OpenAI / Groq / Anthropic]
    end

    subgraph "Application Layer"
    A[Admin Portal] -->|Manage Data| B[(Supabase PostgreSQL)]
    C[Student Portal] -->|Telemetry & Results| B
    C <-->|PDF text and prompts| I
    end

    subgraph "Data Science & Analytics Layer"
    B --> D{Data Ingestion & Cleaning}
    D --> E[Pandas DataFrames]
    E --> F[Exploratory Data Analysis]
    E --> G[Scikit-Learn ML Models]
    end

    subgraph "Presentation Layer"
    F --> H[Streamlit UI Visualizations]
    G --> H
    end

    classDef io fill:#f9f0ff,stroke:#8a2be2,stroke-width:2px,color:#000;
    classDef core fill:#e1f5fe,stroke:#0288d1,stroke-width:2px,color:#000;
    classDef logic fill:#e8f5e9,stroke:#388e3c,stroke-width:2px,color:#000;
    classDef ext fill:#fff3e0,stroke:#e65100,stroke-width:2px,color:#000;

    class A,C,H io;
    class B,E core;
    class D,F,G logic;
    class I ext;
```

---

## Features

| Feature | Description |
| ------- | ----------- |
| **Multi-Provider AI Engine** | Dynamically synthesizes single-choice, multiple-choice, and numerical questions across varying difficulty levels (Easy, Medium, Hard) and target competitive formats (GATE, CAT, UPSC) using Gemini, OpenAI, Groq, or Anthropic |
| **PDF question generation** | Uses text extracted from the start of the uploaded document to guide questions |
| **Cloud PostgreSQL Telemetry** | Supabase PostgreSQL stores scores, elapsed time, review counts and company section totals |
| **Structured Placement Rounds** | Aptitude, technical MCQ, coding, system design, HR, and mock rounds with format enforcement and AI rubric scoring |
| **Company placement practice** | 13 companies, role-specific plans, timed sections, topic drills and performance-based revision |
| **Cohort Leaderboards** | Dynamic hall of fame ranking top performers filtered across domains, subjects, and difficulty tiers |
| **Descriptive Analytics** | Score distributions, duration vs. accuracy curves, and competency breakdowns visualized via Seaborn and Matplotlib |
| **Predictive Modeling** | Built-in Scikit-learn pipelines implementing Binary Classification (Pass/Fail) and K-Means clustering (Learner Segmentation) |

---

## Company placement practice

Open **Student Portal → Take Assessment → Company placement practice** or choose **Placements & Interview Preparation → Company Mock Tests** in the catalog. Pick your company, role and assessment. The preview shows the section order, question counts and time limits. Use **Adjust question counts and timers** to match a campus notice. Set a count to zero to skip a section.

| Mode | What to expect |
| --- | --- |
| Full mock | Take all sections in the selected role's practice plan. |
| Daily aptitude (no AI) | Use built-in questions and worked explanations. Take 12 questions in 16 minutes or focus on one skill for six questions in eight minutes. |
| Aptitude only | Practise without coding or technical questions. Roles with no aptitude sections get a general aptitude set. |
| Sectional test | Choose one section, including quantitative aptitude, verbal reasoning, English, comprehension or data interpretation. |
| Topic practice | Drill one topic such as percentages, assumptions or grammar. |
| Weak-area practice | Repeat the lowest-scoring section across your saved attempts for that company and role. |
| Previous-year pattern (PDF) | Upload a searchable paper you have permission to share. The first 12,000 characters guide the AI provider's question style. The selected plan still controls the sections and timing. |

Plans cover HCLTech, TCS NQT, Infosys, Wipro, Accenture, Cognizant, Capgemini, Tech Mahindra, Deloitte, IBM, Amazon, Microsoft and Google. The [TCS NQT hiring pattern for 2024–26](https://www.tcs.com/careers/india/tcs-all-india-nqt-hiring) and [HCLTech Ascend description](https://www.hcltech.com/careers/campus-hiring) inform those tracks' time budgets. Counts, topic splits and practice scoring are configurable in `company_practice.py`. These exercises are unofficial. Verify the actual format with your placement notice. Written communication and situational judgement exercises do not assess speech, listening or personality.

Each timer starts after generation. Submit or let the timer expire to lock the section, then start the next one. A failed load can be retried without discarding completed sections. One correct answer earns one mark. Skips earn zero. You can choose a deduction for wrong MCQs. Written and coding answers can earn partial marks. If grading fails, the answers stay locked in this session. Use **Retry missing grades** to request only unfinished reviews. The app saves a result and updates the leaderboard only after all submitted answers have grades. The displayed percentage has a floor of zero. The existing 50% threshold is a learning benchmark only.

### Daily aptitude

Choose **Daily aptitude (no AI)** for a local question bank covering quantitative aptitude, English, verbal reasoning and logical reasoning. It includes 30 language questions and 24 numerical and reasoning templates. The bank is shared across companies. The company and role determine the rotation and which history informs the plan. The mixed set puts low scores first using up to three recent graded visits per skill. New skills follow. A focused set starts with the same three questions for that skill and adds three more.

Each day's selection resets at midnight in India. A run that crosses midnight keeps its original selection. Questions can recur on later days. The app still needs its login and database. This mode uses no AI calls. Its results contribute to section performance and stay separate from full-mock readiness. **Speed and accuracy** compares recent objective accuracy, skips and time per attempted question. Personal targets are practice goals only.

**Daily progress** shows skills practised today, your current streak and active days in the last seven days for the selected company and role. A saved daily set counts once per day, even on repeat attempts. Only skills with at least one graded answer count. Yesterday's streak remains open through today. After covering some skills, choose **Finish today's remaining skills** for three questions in four minutes per remaining skill. The full mixed and focused sets are still available.

### Preparing a complete test

The app checks question types, four distinct MCQ choices, answer keys, numeric answers, written reference answers and repeated stems before starting a timer. It also checks simple two-operand arithmetic when the answer is numeric. More complex AI-generated answers can still be wrong.

Questions load in batches of up to eight. The app can make two extra requests to fill gaps. If preparation stops, start again with the same settings and source in the same session to reuse validated questions. A provider error or empty response pauses generation for a manual retry. Each request may count toward provider usage.

### Taking and reviewing a test

Jump between questions using the numbered links. A check shows an answered question and a star shows one you marked for review. The timer warns at five minutes and one minute. Click outside a text box to save a written answer before time expires. The app keeps one active assessment per signed-in browser login in server memory. Refreshing the page restores saved answers, flags and the original deadline. Timers continue during disconnections. Text still being edited may be lost. Use one tab at a time. If you use a personal AI key, re-enter it when prompted after a refresh.

Recovery is temporary. Logout, a server restart, switching workers, six hours without a checkpoint or eviction at the 128-login limit can end recovery. Memory snapshots can contain active questions, submitted text and the company paper excerpt needed to prepare later sections. They exclude API keys. The app writes no new answer files.

**Mistake notebook** collects the latest 100 wrong objective questions during the login. Retry up to five at a time by topic. After checking answers, use **Next questions** to continue through the selection. Correct retries leave the notebook. Missed questions stay available for another round. These drills never enter grades, readiness or rankings. Standard assessments show the original explanation immediately. Select **Explain my mistake** to request extra feedback for an individual question.

**Score** includes skipped questions, deductions and partial marks. **Accuracy** counts correct objective answers among attempted objective questions. Under **Performance & Analytics**, expand **Topic progress** for a company and role to compare topic drills by score, accuracy, questions attempted, skips and time per question. Mixed mocks have no reliable subtopic labels and stay in section progress. Earlier results without a correct count still contribute to score and timing.

### Saving and retrying

Each new assessment has one submission ID. Database setup adds a nullable column and unique index to the attempts table. Existing results remain in place. A failed save keeps answers locked. Use **Retry save** to confirm the same result without repeating grading or adding another row. Both leaderboards use the best percentage per learner, then higher marks, then alphabetical order for equal scores.

For company mocks, choose a personal section target to compare against your results. This setting does not change your grade. **Save missed and marked questions** downloads a text review of these questions, reference answers and explanations without your submitted code or written responses.

**Performance & Analytics** shows readiness for each company and role. It averages the section percentages within each qualifying mock, then averages up to three recent mocks. Each section has equal weight. The test score still uses marks per question. Only fully graded full mocks using the current preset counts, timers, difficulty and zero deduction qualify. Latest change compares the two most recent qualifying mocks in percentage points. Custom attempts still contribute to section progress. Section practice suggests Easy below 50%, Medium from 50% up to 80%, and Hard from 80% upwards. These suggestions use the last three scorable visits to that section with at least five graded questions between them. You can always change the difficulty.

### Forecasts and storage

Admin analytics starts at 20 records. The prediction models use earlier scores, duration and attempt number. They evaluate one attempt at a time using the latest quarter of repeat attempts as the chronological holdout. First attempts and rows without usable dates are excluded. Classification requires both outcomes in the training period. Each validation fold fits its own preprocessing. Clustering describes completed attempts.

On first connection the app adds missing columns for full names, maximum marks and company summaries. Existing integer score columns on attempts and the leaderboard are widened to double precision so future fractional marks are preserved. This operation needs a database role that can alter the tables and can take a table lock. Names and fractional marks omitted by earlier versions cannot be recovered from the integer score alone. Test the upgrade against a disposable database before pointing a new installation at shared data.

## Technology Stack

| Component | Technology |
| --------- | ---------- |
| Application Framework | Streamlit, Python 3.11+ |
| Machine Learning | Scikit-Learn, Pandas, NumPy |
| Database & Storage | Supabase (PostgreSQL 15+), Psycopg2 |
| Generative AI Providers | Google Gemini, OpenAI, Groq, Anthropic |
| Data Visualizations | Matplotlib, Seaborn |
| Document Parsing | PyPDF |
| Testing & Quality | pytest, ruff |
| Containerization | Docker |

---

## Project Structure

```
Learning-Analytics-Engine/
├── app.py                      # Main Streamlit web application and routing
├── pages/
│   ├── Student_Portal.py       # Assessment engine and student telemetry dashboard
│   └── Admin_Portal.py         # Cohort analytics, user management, and ML reports
├── auth_utils.py               # Authentication and password hashing routines
├── auth_rules.py               # RBAC permission rules
├── db_utils.py                 # PostgreSQL connection lifecycle and migrations
├── llm_utils.py                # Multi-LLM provider client and RAG prompt logic
├── analytics.py                # Statistical aggregations and plot generators
├── ml_models.py                # Scikit-learn classification and clustering models
├── placement.py                # Mock interview rounds and rubric evaluation
├── company_practice.py         # Practice plans, generation checks and section scoring
├── exam_ui.py                  # Timer, question links and review controls
├── company_portal.py           # Company setup, timers, review and practice history
├── domains_catalog.json        # Pre-configured assessment taxonomies
├── tests/                      # Automated test suite
├── Dockerfile                  # Container definition
├── requirements.txt            # Python dependencies
└── README.md
```

---

## Setup and Installation

### Prerequisites

- Python 3.11+
- A [Supabase Account](https://supabase.com/) with an active PostgreSQL project
- API keys for at least one supported AI provider (Gemini, OpenAI, Groq, or Anthropic)

### 1. Clone the repository

```bash
git clone https://github.com/Shashank17singh/Learning-Analytics-Engine.git
cd Learning-Analytics-Engine
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure secrets

Create `.streamlit/secrets.toml` in the repository root:

```toml
# Database Connection (Required)
DATABASE_URL="postgresql://postgres:YOUR_PASSWORD@db.your-supabase-url.supabase.co:5432/postgres"

# Administrator Account Setup
ADMIN_PASSWORD="your-secure-admin-password"

# AI Provider Configurations (At least one required)
GEMINI_API_KEY="your-gemini-api-key"
OPENAI_API_KEY="your-openai-api-key"
GROQ_API_KEY="your-groq-api-key"
ANTHROPIC_API_KEY="your-anthropic-api-key"
```

### 4. Run the application

```bash
streamlit run app.py
```

The application opens locally at `http://localhost:8501`.

---

## Running the Tests

Execute automated tests:

```bash
pytest tests/
```

Run static code analysis and linting:

```bash
ruff check .
```

---

## Deployment

The platform is containerized and deployable to any standard container service:

```bash
docker build -t learning-analytics-engine .
docker run -p 8501:8501 learning-analytics-engine
```

Live deployment is hosted on Streamlit Community Cloud at [learning-analytics-engine.streamlit.app](https://learning-analytics-engine.streamlit.app/).

---

## Operational Considerations & Limitations

- The general PDF assessment uses the first 30,000 extracted characters. Scanned pages may need OCR.
- **Rubric-Based Code Evaluation**: Programming assessment submissions in technical interview tracks are evaluated by LLM rubric analysis and static pattern verification rather than containerized execution.

---

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
