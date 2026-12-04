# Task 2: Building the JABA Application
## Application supports:
* A one-command or clearly scripted local setup (e.g., docker-compose up or setup.sh +
README.md) and pre-seeded credentials for your test accounts.
* Cross-Platform Portability (Important for Part 2): Your teammates and the Part 2 auditing team
may run Windows, macOS (including Apple Silicon/ARM), or Linux. Do not rely on OS-specific
paths, platform-locked binaries, or undocumented local database services. Ensure your setup
works across operating systems (e.g., using Docker with multi-arch images, a Python venv +
requirements.txt with SQLite, or Node.js) and clearly list the exact local URL/port (e.g.,
http://localhost:8000) and pre-seeded test credentials (user1, user2, and admin) in README.md.
* Server-Side Session Management: Issuing high-entropy session identifiers upon session
creation, maintaining server-side session state (e.g., database or in-memory store), and validating
session tokens on subsequent requests.
* Three Distinct User Roles/States:
  * An unauthenticated (anonymous) visitor.
  * An authenticated standard user authorized to access/modify only their own resources.
  * An authenticated administrator authorized to conduct protected operations.
* At least two protected operations (e.g., viewing private profile/records and updating/deleting a
resource) enforced via session-linked authorization.

## Reflection: How AI Was Used
* **Braden:** Used Gemini 4 Hydrogen to build inventory/IDOR features, fixed auth rate-limiting/logging, wrote security tests, review code. Also used Gemini 4 Neon to double-check our QAS and Requirements for grammar and comprehensiveness.
* **Alexa:** Used OpenAI Codex to integrate shared Flask implementation and build the initial app foundation/skeleton. This includes user and inventory models, server sessions, authentication helper methods, login/logout behaviour, all while sticking to our security requirements. Grammarly was used for the team PDF to check grammar. 
* **Jackson:** [Describe AI usage]
* **Adrian:** Used Gemini Neon model to build the admin functionality and html file, implemented the failed log in counter checker, and fixed any mistakes that could have caused issues for other users.
