# ReviewPro AI - Business Review Management System

A production-ready Flask application for collecting and managing business reviews powered by Google Gemini AI. It features a mobile-first design, QR code generation, and a dynamic categorized tagging system for both public feedback and internal AI guidance.

## 🚀 Key Features

- **AI-Powered Review Generation**: Integrates Google Gemini to generate natural, human-sounding reviews (30-40 words) based on user-selected tags and internal business keywords.
- **Mobile-First Review Page**: Optimized for scanning QR codes on the go, featuring a sleek Indigo-themed modern UI.
- **Admin Dashboard**:
    - **Business Management**: Add, edit, and delete business locations.
    - **QR Code System**: Automatic generation of QR codes for each business, with a high-resolution "Poster Download" feature for physical printing.
    - **Categorized Tags**: Define public tags for customers to select (e.g., "Great Service") and internal AI keywords to guide generation (e.g., "Atmosphere: Cozy").
- **Customizable Constraints**: Set specific min/max word counts per business.
- **Multi-language Support**: Generates reviews in English, Hindi, and Hinglish.

## 🛠️ Technical Stack

- **Backend**: Flask (Python 3.13+)
- **Database**: SQLAlchemy (SQLite for development, PostgreSQL ready)
- **AI**: Google Generative AI (Gemini 1.5 Flash)
- **Frontend**: Bootstrap 5.3, Inter Font, html2canvas (for posters)
- **Testing**: PyTest (15+ unit and integration tests)

## 📦 Installation & Setup

1. **Clone and Enter Directory**:
    ```powershell
    cd c:\Projects\Review
    ```

2. **Create Virtual Environment**:
    ```powershell
    python -m venv .venv
    .\.venv\Scripts\activate
    ```

3. **Install Dependencies**:
    ```powershell
    pip install -r requirements.txt
    ```

4. **Configure Environment**:
    Create a `.env` file in the root directory:
    ```env
    GEMINI_API_KEY=your_api_key_here
    BASE_URL=https://yourdomain.com  # Required for correct QR code links
    SECRET_KEY=generate-a-random-string
    ```

5. **Initialize Database**:
    ```powershell
    python -m flask --app wsgi init-db
    ```

6. **Run Application**:
    ```powershell
    python -m flask --app wsgi run
    ```

## 🌐 IIS Deployment

This project includes a `web.config` for hosting on Windows IIS via FastCGI.

1. Install `wfastcgi`: `pip install wfastcgi`
2. Enable wfastcgi: `wfastcgi-enable`
3. Point your IIS site to the project root and ensure the `.venv` path in `web.config` matches your server setup.

## 🧪 Running Tests

Ensure your environment is active and run:
```powershell
.\.venv\Scripts\python -m pytest
```

## 📁 Project Structure

- `review_app/app/`: Core application logic.
    - `admin/`: Dashboard routes and forms.
    - `public/`: Mobile review page and submission logic.
    - `models.py`: Database schema (Business, Category, Tag, Submissions).
    - `utils/`: QR generation, Gemini API wrapper, and slug logic.
- `static/`: CSS, JS, and generated QR codes.
- `templates/`: Jinja2 HTML templates.
- `tests/`: Automated test suite.

---
*Developed with modern UX practices and AI-driven efficiency.*
