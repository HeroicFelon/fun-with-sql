---

# ⚙️ **Coding Agent Rules — FastAPI + Celery + SQLAlchemy Edition**

## **1. FastAPI Rules (Async API Layer)**
These rules ensure the API stays fast, non‑blocking, and clean.

### **1.1. Async-Only Endpoints**
- All endpoints must be `async def`.
- Never call blocking code directly inside an endpoint.
- If blocking work is unavoidable, wrap it in:
  - `run_in_threadpool`, or  
  - offload to Celery.

### **1.2. No Business Logic in Routes**
Routes may only:
- validate input  
- call application use cases  
- return responses  

Everything else belongs in:
- domain services  
- application use cases  
- repositories  
- Celery tasks  

### **1.3. Pydantic v2 Everywhere**
- Use Pydantic models for request/response schemas.
- Never expose ORM models directly.

### **1.4. Dependency Injection for DB Sessions**
- Use `async_sessionmaker` with FastAPI dependencies.
- Never create sessions manually inside endpoints.

---

## **2. Celery Rules (Background Task Layer)**
These rules keep your worker clean, reliable, and scalable.

### **2.1. Celery Handles All Heavy Work**
- Story generation must **always** happen in Celery.
- FastAPI should only enqueue tasks and return task IDs.

### **2.2. Tasks Must Be Idempotent**
- A task must be safe to retry.
- No side effects before validation.
- No partial writes without handling rollback.

### **2.3. Tasks Must Use Repositories**
- No raw SQL inside tasks.
- No direct ORM session creation.
- Use the same repository interfaces as the API layer.

### **2.4. Task Flow Enforcement**
Every story generation request must follow this sequence:

1. API stores a “pending” story record  
2. API enqueues Celery task with story ID  
3. Celery loads the prompt from DB  
4. Celery generates the story  
5. Celery updates DB with final text + status  

Tasks must never:
- accept raw prompts directly  
- write to DB without validation  
- return large payloads  

---

## **3. SQLAlchemy 2.0 Rules (Persistence Layer)**
These rules enforce modern SQLAlchemy patterns.

### **3.1. Async Engine Only**
- Use `create_async_engine`.
- Use `async_sessionmaker`.
- Use `async with session.begin()` for transactions.

### **3.2. ORM Models Live in Domain/Infrastructure Boundary**
- Domain defines the entity shape.
- Infrastructure defines the ORM mapping.

### **3.3. Use SQLAlchemy 2.0 Query Style**
- Use `select()` instead of ORM query.
- Use `session.execute(select(...))`.
- Use `Mapped[]` and `mapped_column`.

### **3.4. Repositories Are Mandatory**
- No DB access outside repositories.
- Repositories return domain objects, not ORM models.
- Repositories must be async.

---

## **4. Clean Architecture Rules**
These rules keep your project modular and maintainable.

### **4.1. Layer Responsibilities**
**Domain Layer**  
- Entities  
- Value objects  
- Domain services  
- No framework imports  

**Application Layer**  
- Use cases  
- DTOs  
- Orchestrators  
- Calls domain + repositories  

**Infrastructure Layer**  
- SQLAlchemy models  
- Celery tasks  
- Repository implementations  
- LLM adapters  

**Interface Layer**  
- FastAPI routes  
- Request/response mappers  

### **4.2. Dependency Direction**
- Domain → nothing  
- Application → domain  
- Infrastructure → application + domain  
- Interface → application  

### **4.3. No Cross-Layer Violations**
- Routes cannot import SQLAlchemy models.  
- Celery tasks cannot import FastAPI.  
- Domain cannot import Celery or SQLAlchemy.  

---

## **5. LLM Integration Rules**
These rules keep your story generator modular and testable.

### **5.1. Use an Adapter Pattern**
Define a `StoryGenerator` interface in the domain layer.

Implement adapters:
- `OpenAIStoryGenerator`
- `OllamaStoryGenerator`
- `MockStoryGenerator` (for tests)

### **5.2. Prompt Validation**
- Validate prompts before enqueuing Celery tasks.
- Store prompts in DB for reproducibility.

### **5.3. No LLM Calls in API Layer**
- Only Celery tasks may call the LLM.

---

## **6. Interaction Rules (How the Agent Works With You)**
These rules shape how your coding agent collaborates.

### **6.1. Ask Before Generating Large Structures**
If the user asks for:
- a new module  
- a new endpoint  
- a new Celery task  
- a new repository  

The agent must ask:
> “Do you want the full implementation or just the core logic?”

### **6.2. Provide Two Approaches**
For any design decision:
- **Approach A:** scalable, clean  
- **Approach B:** simpler, faster  

### **6.3. Maintain Consistency Across Files**
- Same naming conventions  
- Same async patterns  
- Same SQLAlchemy style  

### **6.4. Never Overwrite Without Warning**
If regenerating a file:
- explain what changed  
- explain why  
- provide a diff-style summary  

---

## **7. Safety & Reliability Rules**
These rules prevent subtle bugs.

### **7.1. No Blocking Code in Async Context**
If blocking code is required:
- wrap in `run_in_threadpool`, or  
- offload to Celery  

### **7.2. No Secrets in Code**
- Use environment variables  
- Use Pydantic Settings  

### **7.3. Celery Tasks Must Have**
- timeouts  
- retries  
- logging  
- error handling  

---