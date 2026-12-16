\# ✨ VAANI — Your Voice. Your Banking. Your Intelligence.



<p align="center">

&#x20; <img src="https://img.shields.io/badge/AI-Powered-8B5CF6?style=for-the-badge" />

&#x20; <img src="https://img.shields.io/badge/OpenAI-Integrated-10A37F?style=for-the-badge\&logo=openai\&logoColor=white" />

&#x20; <img src="https://img.shields.io/badge/React-Frontend-61DAFB?style=for-the-badge\&logo=react\&logoColor=black" />

&#x20; <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge\&logo=fastapi\&logoColor=white" />

&#x20; <img src="https://img.shields.io/badge/Python-Backend%20Logic-3776AB?style=for-the-badge\&logo=python\&logoColor=white" />

</p>



<p align="center">

&#x20; <strong>A conversational AI banking assistant designed to make digital banking feel more human, accessible, and intelligent.</strong>

</p>



<p align="center">

&#x20; <em>Less navigating. More conversing. Banking that understands you.</em>

</p>



\---



\## 🌷 1. What is VAANI?



\*\*VAANI\*\* is an AI-powered conversational banking assistant that reimagines how people interact with digital banking services.



Traditional banking applications require users to navigate multiple screens, remember complicated menu structures, and understand financial terminology before completing even simple tasks.



VAANI takes a different approach.



Instead of navigating through endless menus, users can simply communicate with VAANI using natural language. They can ask questions, explore banking services, understand transactions, learn about financial products, and receive contextual assistance through an intelligent conversational interface.



Powered by the \*\*OpenAI API\*\*, VAANI is designed to understand user intent, maintain conversational context, and provide helpful responses in multiple languages.



Whether someone prefers English, Hindi, or Hinglish, VAANI aims to make banking conversations feel natural.



\### 💡 The idea behind VAANI



Imagine asking:



\- "What is my account balance?"

\- "Explain the difference between an FD and a savings account."

\- "I want to understand the loan options available to me."

\- "Show me my recent transactions."

\- "Mujhe fixed deposit ke baare mein samjhao."

\- "Is this banking message a scam?"



Instead of searching through different banking sections, users can simply ask VAANI.



\*\*The goal is simple: make banking more conversational, understandable, and accessible.\*\*



\---



\## 🎯 2. The Problem We Are Solving



Digital banking has become increasingly accessible, but accessibility does not always mean simplicity.



Many users still experience difficulties with:



| Problem | How VAANI Addresses It |

|---|---|

| Complicated banking interfaces | Natural-language conversations instead of menu-heavy navigation |

| Language barriers | English, Hindi, and Hinglish support |

| Difficulty understanding financial products | AI-assisted explanations of banking concepts |

| Repetitive navigation | Conversational access to banking journeys |

| Uncertainty about suspicious messages | Scam-awareness guidance |

| Limited human-like assistance | Context-aware AI conversations |

| Difficulty using text-based interfaces | Browser-based speech input and spoken responses |



VAANI brings these experiences together through a single conversational interface.



\---



\## 🚀 3. Key Features



\### 🧠 AI-Powered Conversations



VAANI integrates OpenAI's Responses API to provide intelligent, context-aware conversational assistance.



It is designed to:

\- Understand natural-language questions.

\- Interpret banking-related user intent.

\- Generate contextual responses.

\- Explain complex banking concepts in simpler language.

\- Maintain conversational continuity.

\- Support different ways of expressing the same request.



\### 🌍 Multilingual Communication



Banking should not require everyone to communicate in the same language.



VAANI supports:

\- English

\- Hindi

\- Hinglish



Users can communicate naturally without having to follow a rigid command structure.



\### 🎙️ Voice-Based Interaction



VAANI incorporates browser speech capabilities to make conversations more accessible.



Features include:

\- Speech-to-text input.

\- Voice-based user interaction.

\- Text-to-speech responses.

\- Conversational interaction without continuously typing.



The speech experience uses browser-supported speech functionality.



\### 🏦 Conversational Banking Journeys



VAANI brings multiple banking-related journeys into one interface.



\*\*Account Services\*\*

\- Account-related queries.

\- Balance-related demonstrations.

\- General account assistance.



\*\*Fixed Deposits\*\*

\- Fixed deposit information.

\- Explanations of FD-related concepts.

\- Assistance exploring deposit options.



\*\*Loan Services\*\*

\- Loan-related queries.

\- Loan product explanations.

\- General guidance about borrowing.



\*\*Card Services\*\*

\- Banking card information.

\- Card-related assistance.

\- General guidance about card services.



\*\*Transaction Assistance\*\*

\- Exploring transaction information.

\- Understanding transaction-related queries.

\- Conversational transaction assistance.



\*Note: The current project uses fictional/demo banking data. It is not connected to an actual bank or financial account.\*



\### 🛡️ VAANI Shield — Security-Oriented Interaction



Security is an important part of conversational banking.



VAANI includes a simulated security layer called \*\*VAANI Shield\*\*, designed to demonstrate safer banking interactions.



Its intended capabilities include:

\- Authentication-style interaction flows.

\- Confirmation before sensitive simulated actions.

\- Audit-oriented activity tracking.

\- Security-conscious conversational journeys.

\- Scam-awareness guidance.



VAANI Shield is a demonstration of security-oriented product design, not a production banking authentication system.



\### 🚨 Scam Awareness \& Safety Guidance



Financial awareness is just as important as financial convenience.



VAANI can help users understand potentially suspicious banking messages and provide general guidance on recognizing common scam patterns.



The objective is to encourage users to be more careful with:

\- Suspicious links.

\- Unexpected payment requests.

\- Requests for confidential banking information.

\- Impersonation attempts.

\- Unusual financial communications.



\### 🤝 Human Handover



AI should assist people, not eliminate the importance of human support.



VAANI includes a human-handover concept for situations where users may need additional assistance beyond automated conversations.



\---



\## 🏗️ 4. System Architecture



VAANI follows a frontend-backend architecture, separating the user interface from AI processing and application logic.



```text

&#x20;                ┌──────────────────────┐

&#x20;                │        USER          │

&#x20;                │                      │

&#x20;                │  Text / Voice Input  │

&#x20;                └──────────┬───────────┘

&#x20;                           │

&#x20;                           ▼

&#x20;                ┌──────────────────────┐

&#x20;                │     REACT + VITE     │

&#x20;                │                      │

&#x20;                │ Conversational UI    │

&#x20;                │ Speech Interaction  │

&#x20;                │ Chat Management      │

&#x20;                └──────────┬───────────┘

&#x20;                           │

&#x20;                      HTTP / API

&#x20;                           │

&#x20;                           ▼

&#x20;                ┌──────────────────────┐

&#x20;                │    FASTAPI BACKEND   │

&#x20;                │                      │

&#x20;                │ Request Processing   │

&#x20;                │ Application Logic    │

&#x20;                │ Banking Journeys     │

&#x20;                │ VAANI Shield         │

&#x20;                └──────────┬───────────┘

&#x20;                           │

&#x20;                           ▼

&#x20;                ┌──────────────────────┐

&#x20;                │     OPENAI API       │

&#x20;                │                      │

&#x20;                │ Responses API        │

&#x20;                │ Natural Language     │

&#x20;                │ Contextual AI Output │

&#x20;                └──────────┬───────────┘

&#x20;                           │

&#x20;                           ▼

&#x20;                ┌──────────────────────┐

&#x20;                │    AI RESPONSE       │

&#x20;                │                      │

&#x20;                │ Contextual Assistance│

&#x20;                │ Multilingual Output  │

&#x20;                └──────────┬───────────┘

&#x20;                           │

&#x20;                           ▼

&#x20;                ┌──────────────────────┐

&#x20;                │     USER INTERFACE   │

&#x20;                │ Text / Voice Output  │

&#x20;                └──────────────────────┘

```



\### Architecture Breakdown



| Component | Responsibility |

|---|---|

| React | Builds the interactive conversational interface |

| Vite | Frontend development and build tooling |

| FastAPI | Handles backend API requests and application logic |

| OpenAI Responses API | Provides AI-powered conversational intelligence |

| Browser Speech APIs | Enable speech recognition and spoken responses |

| VAANI Shield | Demonstrates security-oriented interaction flows |



\### Request Lifecycle



1\. A user submits a question through text or voice.

2\. The React frontend captures the input.

3\. The frontend sends the request to the FastAPI backend.

4\. The backend processes the request and handles the relevant application logic.

5\. The OpenAI Responses API generates an AI response where appropriate.

6\. The backend returns the response to the frontend.

7\. VAANI displays the response and can provide speech output.



\---



\## 🛠️ 5. Technology Stack



\### Frontend



| Technology | Purpose |

|---|---|

| React.js | Component-based user interface |

| Vite | Frontend development server and build tool |

| JavaScript | Application logic |

| HTML5 | Application structure |

| CSS3 | Styling and responsive interface |

| Browser Speech APIs | Voice input and speech output |



\### Backend



| Technology | Purpose |

|---|---|

| Python | Backend programming language |

| FastAPI | REST API development |

| Uvicorn | ASGI server |

| OpenAI API | AI-powered conversational intelligence |

| Python-dotenv | Environment variable management |



\### AI Integration



| Technology | Purpose |

|---|---|

| OpenAI Responses API | Generates contextual AI responses |

| Configurable OpenAI Model | Allows model selection through environment configuration |



\---



\## 📁 6. Project Structure



```text

vaani-3-openai-integrated/

│

├── VAANI/

│   │

│   ├── backend/

│   │   ├── app/

│   │   │   └── main.py

│   │   │

│   │   ├── requirements.txt

│   │   └── .env

│   │

│   └── frontend/

│       ├── src/

│       │   ├── App.jsx

│       │   ├── main.jsx

│       │   └── styles.css

│       │

│       ├── index.html

│       ├── package.json

│       └── package-lock.json

│

└── README.md

```



\*The structure above represents the main application files. Additional files may exist in the repository.\*



\---



\## ⚙️ 7. Installation \& Setup



Follow these steps to run VAANI locally.



\### Prerequisites



Make sure you have installed:



\- Python 3.10 or later.

\- Node.js and npm.

\- Git.

\- An OpenAI API key.



\### Step 1: Clone the Repository



```bash

git clone https://github.com/pratyusha87/VAANI.git

```



Navigate to the project directory:



```bash

cd VAANI

```



\### Step 2: Configure the Backend



Navigate to the backend directory:



```bash

cd VAANI/backend

```



Create a virtual environment:



```bash

python -m venv .venv

```



Activate it on Windows PowerShell:



```powershell

.\\.venv\\Scripts\\Activate.ps1

```



On macOS/Linux:



```bash

source .venv/bin/activate

```



Install the required dependencies:



```bash

pip install -r requirements.txt

```



\### Step 3: Configure Environment Variables



Create a `.env` file inside `VAANI/backend/`.



Add your configuration:



```env

OPENAI\_API\_KEY=your\_openai\_api\_key

OPENAI\_MODEL=your\_model\_name

```



\*\*Important:\*\* Replace the placeholder values with your own valid credentials and a model available to your API account.



Never commit your actual API key to GitHub.



\### Step 4: Start the Backend Server



From the backend directory, run:



```bash

uvicorn app.main:app --reload --port 8001

```



The backend should now be accessible at:



```text

http://127.0.0.1:8001

```



Health check:



```text

http://127.0.0.1:8001/api/health

```



\### Step 5: Start the Frontend



Open a new terminal and navigate to:



```bash

cd VAANI/frontend

```



Install frontend dependencies:



```bash

npm install

```



Start the Vite development server:



```bash

npm run dev

```



Open the local URL displayed in your terminal, usually:



```text

http://localhost:5173

```



\### Step 6: Start Conversing with VAANI!



Once both servers are running, open the frontend in your browser and begin interacting with your AI banking assistant.



\---



\## 🔐 8. Security \& Privacy Considerations



VAANI has been designed with security-conscious development practices in mind.



Important considerations include:



\- API credentials are configured through environment variables.

\- OpenAI credentials should remain on the backend.

\- The frontend communicates with the backend rather than directly exposing the API key.

\- VAANI Shield demonstrates confirmation-oriented interaction flows.

\- Scam-awareness guidance encourages safer financial behaviour.



\*\*Security Disclaimer:\*\* VAANI is an educational and demonstration project. Its simulated authentication, confirmation, audit, and banking workflows are not substitutes for production-grade banking security, regulatory compliance, or real financial infrastructure.



Do not enter real banking credentials, account numbers, OTPs, PINs, or confidential financial information.



\---



\## 🎯 9. What Makes VAANI Different?



VAANI is not simply another chatbot with a banking-themed interface.



Its core idea is to bring several user experiences together:



\*\*Conversational First:\*\* Banking journeys begin with natural-language interaction rather than complicated navigation.



\*\*AI-Driven Assistance:\*\* OpenAI integration provides intelligent responses beyond predefined static messages.



\*\*Language Inclusivity:\*\* English, Hindi, and Hinglish make interactions more accessible.



\*\*Voice Accessibility:\*\* Speech-based interaction offers another way to communicate with the application.



\*\*Security-Aware Design:\*\* VAANI Shield introduces confirmation and security-oriented concepts into conversational banking.



\*\*Human-Centred Approach:\*\* The human-handover concept recognizes that some situations require human assistance.



\---



\## 🔮 10. Future Scope



VAANI has significant potential for further development.



Possible future enhancements include:



\- Integration with authorized banking APIs.

\- Real-time account information through secure banking integrations.

\- Production-grade identity verification.

\- Secure transaction execution with explicit authorization.

\- Personalized financial insights.

\- Advanced fraud and suspicious-activity detection.

\- Improved multilingual speech recognition.

\- Context-aware conversation memory.

\- Accessibility improvements.

\- Analytics and monitoring dashboards.

\- Secure deployment using cloud infrastructure.



These are potential extensions, not claims about currently implemented functionality.



\---



\## 🧪 11. Testing the Application



The following areas are useful for evaluating VAANI:



| Testing Area | What to Verify |

|---|---|

| Backend health | API health endpoint responds successfully |

| AI integration | Backend can communicate with the configured OpenAI model |

| Text conversations | Natural-language questions receive appropriate responses |

| Multilingual support | English, Hindi, and Hinglish interactions |

| Voice interaction | Browser speech input and output |

| Banking journeys | Account, FD, loan, card, and transaction demonstrations |

| VAANI Shield | Simulated authentication and confirmation flows |

| Error handling | Appropriate behaviour when API requests fail |



\---



\## 💻 12. Development Philosophy



VAANI is built around one important principle:



> Technology should adapt to people, not force people to adapt to technology.



Banking is an essential part of everyday life. Its digital experiences should be understandable, accessible, and convenient for everyone.



By combining conversational AI, multilingual interaction, voice capabilities, and banking-oriented application workflows, VAANI explores a more natural approach to digital banking.



\---



\## 👩‍💻 13. About the Project



\*\*Project Name:\*\* VAANI – AI-Powered Conversational Banking Assistant



\*\*Project Category:\*\* Artificial Intelligence | Conversational AI | FinTech



\*\*Development Focus:\*\* Full-Stack Development and AI Integration



\*\*AI Integration:\*\* OpenAI Responses API



\*\*Frontend:\*\* React.js + Vite



\*\*Backend:\*\* Python + FastAPI



\*\*Repository:\*\* \[VAANI on GitHub](https://github.com/pratyusha87/VAANI)



\---



\## 💜 A Final Thought



Banking should be more than transactions, dashboards, and complicated interfaces.



It should be a conversation that understands what people need.



\*\*VAANI is a step towards that vision.\*\*



<p align="center">

&#x20; <strong>VAANI — Your Voice. Your Banking. Your Intelligence.</strong>

</p>



<p align="center">

&#x20; Made with 💜 and a vision for more human-centred technology.

</p>



