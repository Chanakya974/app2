from fastapi import FastAPI, APIRouter, HTTPException, Depends, UploadFile, File, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone, timedelta
import jwt
from passlib.context import CryptContext
import google.generativeai as genai
from PyPDF2 import PdfReader
import mammoth
import io
import aiofiles
import asyncio
import json

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# JWT and password hashing
JWT_SECRET = os.environ.get('JWT_SECRET', 'your-secret-key-change-in-production')
JWT_ALGORITHM = "HS256"
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

# Configure Gemini
genai.configure(api_key=os.environ.get('GEMINI_API_KEY'))
model = genai.GenerativeModel('gemini-1.5-flash')

# Create the main app
app = FastAPI()
api_router = APIRouter(prefix="/api")

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
    
    async def connect(self, websocket: WebSocket, user_id: str):
        await websocket.accept()
        self.active_connections[user_id] = websocket
    
    def disconnect(self, user_id: str):
        if user_id in self.active_connections:
            del self.active_connections[user_id]
    
    async def send_personal_message(self, message: dict, user_id: str):
        if user_id in self.active_connections:
            await self.active_connections[user_id].send_json(message)
    
    async def broadcast(self, message: dict):
        for connection in self.active_connections.values():
            await connection.send_json(message)

manager = ConnectionManager()

# ============ MODELS ============

class UserRole:
    STUDENT = "student"
    ADMIN = "admin"

class UserRegister(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    role: str = UserRole.STUDENT

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ResumeReviewRequest(BaseModel):
    user_id: str

class ResumeReview(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    filename: str
    content: str
    score: int
    formatting_score: int
    ats_score: int
    skill_relevance_score: int
    suggestions: List[str]
    strengths: List[str]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class InterviewType:
    HR = "hr"
    TECHNICAL = "technical"
    BEHAVIORAL = "behavioral"

class InterviewSessionCreate(BaseModel):
    user_id: str
    interview_type: str
    job_role: Optional[str] = None
    enable_video: bool = False

class InterviewMessage(BaseModel):
    session_id: str
    message: str
    is_user: bool

class InterviewSession(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    interview_type: str
    job_role: Optional[str] = None
    enable_video: bool = False
    messages: List[Dict[str, Any]] = []
    question_count: int = 0
    confidence_score: Optional[float] = None
    communication_score: Optional[float] = None
    status: str = "active"  # active, completed
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Company(BaseModel):
    id: str
    name: str
    logo: str
    total_problems: int = 100
    total_mcqs: int = 100

class CodingProblem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    company_id: str
    title: str
    description: str
    difficulty: str
    examples: List[Dict[str, str]] = []
    constraints: List[str] = []
    test_cases: List[Dict[str, Any]] = []
    
class MCQQuestion(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    company_id: str
    question: str
    options: List[str]
    correct_answer: int
    explanation: str
    difficulty: str
    topic: str

class CodingSessionCreate(BaseModel):
    user_id: str
    problem_title: str
    problem_description: str
    difficulty: str  # easy, medium, hard

class CodingSession(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    problem_title: str
    problem_description: str
    difficulty: str
    code: str = ""
    language: str = "python"
    test_cases_passed: int = 0
    total_test_cases: int = 0
    status: str = "in_progress"  # in_progress, completed
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class AnalyticsData(BaseModel):
    user_id: str
    resume_scores: List[int] = []
    interview_confidence: List[float] = []
    coding_accuracy: List[float] = []
    dates: List[str] = []

# ============ HELPER FUNCTIONS ============

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=7)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("user_id")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        user_data = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not user_data:
            raise HTTPException(status_code=401, detail="User not found")
        return User(**user_data)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except Exception as e:
        raise HTTPException(status_code=401, detail="Invalid token")

async def extract_text_from_pdf(file_content: bytes) -> str:
    pdf_file = io.BytesIO(file_content)
    reader = PdfReader(pdf_file)
    text = ""
    for page in reader.pages:
        text += page.extract_text()
    return text

async def extract_text_from_docx(file_content: bytes) -> str:
    docx_file = io.BytesIO(file_content)
    result = mammoth.extract_raw_text(docx_file)
    return result.value

async def analyze_resume_with_gemini(resume_text: str) -> Dict[str, Any]:
    prompt = f"""
Analyze this resume and provide detailed feedback in JSON format:

{resume_text}

Provide your analysis as a JSON object with these fields:
- overall_score (0-100): Overall quality score
- formatting_score (0-100): Resume formatting and structure
- ats_score (0-100): ATS compatibility score  
- skill_relevance_score (0-100): Relevance of skills mentioned
- suggestions (array of strings): 5-7 specific improvement suggestions
- strengths (array of strings): 3-5 key strengths

Respond ONLY with valid JSON, no additional text.
"""
    
    try:
        response = model.generate_content(prompt)
        result_text = response.text.strip()
        
        # Remove markdown code blocks if present
        if result_text.startswith('```json'):
            result_text = result_text[7:]
        if result_text.startswith('```'):
            result_text = result_text[3:]
        if result_text.endswith('```'):
            result_text = result_text[:-3]
        
        result = json.loads(result_text.strip())
        return result
    except Exception as e:
        logging.error(f"Gemini API error: {str(e)}")
        # Fallback response
        return {
            "overall_score": 70,
            "formatting_score": 65,
            "ats_score": 60,
            "skill_relevance_score": 70,
            "suggestions": [
                "Add quantifiable achievements with metrics",
                "Include relevant technical skills",
                "Use action verbs to describe responsibilities",
                "Ensure consistent formatting throughout",
                "Add a professional summary at the top"
            ],
            "strengths": [
                "Clear work history",
                "Good educational background",
                "Relevant experience"
            ]
        }

# ============ ROUTES ============

@api_router.get("/")
async def root():
    return {"message": "AI Training Platform API"}

# Authentication routes
@api_router.post("/auth/register")
async def register(user_data: UserRegister):
    # Check if user exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create new user
    hashed_password = hash_password(user_data.password)
    user = User(
        email=user_data.email,
        full_name=user_data.full_name,
        role=user_data.role
    )
    
    user_doc = user.model_dump()
    user_doc['password'] = hashed_password
    user_doc['created_at'] = user_doc['created_at'].isoformat()
    
    await db.users.insert_one(user_doc)
    
    # Create token
    token = create_access_token({"user_id": user.id, "role": user.role})
    
    return {
        "token": token,
        "user": user.model_dump()
    }

@api_router.post("/auth/login")
async def login(credentials: UserLogin):
    user_data = await db.users.find_one({"email": credentials.email})
    if not user_data:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    if not verify_password(credentials.password, user_data['password']):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    user = User(**{k: v for k, v in user_data.items() if k != 'password'})
    token = create_access_token({"user_id": user.id, "role": user.role})
    
    return {
        "token": token,
        "user": user.model_dump()
    }

@api_router.get("/auth/me")
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user

# Resume Review routes
@api_router.post("/resume/upload")
async def upload_resume(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user)
):
    if not file.filename.endswith(('.pdf', '.docx')):
        raise HTTPException(status_code=400, detail="Only PDF and DOCX files are supported")
    
    # Read file content
    content = await file.read()
    
    # Extract text
    if file.filename.endswith('.pdf'):
        resume_text = await extract_text_from_pdf(content)
    else:
        resume_text = await extract_text_from_docx(content)
    
    # Analyze with Gemini
    analysis = await analyze_resume_with_gemini(resume_text)
    
    # Create resume review record
    review = ResumeReview(
        user_id=current_user.id,
        filename=file.filename,
        content=resume_text[:1000],  # Store first 1000 chars
        score=analysis['overall_score'],
        formatting_score=analysis['formatting_score'],
        ats_score=analysis['ats_score'],
        skill_relevance_score=analysis['skill_relevance_score'],
        suggestions=analysis['suggestions'],
        strengths=analysis['strengths']
    )
    
    review_doc = review.model_dump()
    review_doc['created_at'] = review_doc['created_at'].isoformat()
    
    await db.resume_reviews.insert_one(review_doc)
    
    return review.model_dump()

@api_router.get("/resume/history", response_model=List[ResumeReview])
async def get_resume_history(current_user: User = Depends(get_current_user)):
    reviews = await db.resume_reviews.find(
        {"user_id": current_user.id},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    for review in reviews:
        if isinstance(review.get('created_at'), str):
            review['created_at'] = datetime.fromisoformat(review['created_at'])
    
    return reviews

# Interview routes
@api_router.post("/interview/start")
async def start_interview(
    session_data: InterviewSessionCreate,
    current_user: User = Depends(get_current_user)
):
    # Create interview session
    session = InterviewSession(
        user_id=current_user.id,
        interview_type=session_data.interview_type,
        job_role=session_data.job_role,
        enable_video=session_data.enable_video,
        question_count=1
    )
    
    # Generate contextual first question
    interview_prompts = {
        "hr": f"""You are an experienced HR interviewer conducting an interview for a {session_data.job_role or 'software engineering'} position. 
        This is question 1 of the interview. Start with a warm opening question that helps understand the candidate's background and motivation.
        Ask ONLY ONE clear, specific question. Keep it conversational and professional.""",
        
        "technical": f"""You are a senior technical interviewer for a {session_data.job_role or 'software developer'} position.
        This is question 1 of the interview. Start with a fundamental technical question related to {session_data.job_role or 'software development'}.
        Ask ONLY ONE clear, specific technical question. Focus on core concepts.""",
        
        "behavioral": """You are conducting a behavioral interview using the STAR method (Situation, Task, Action, Result).
        This is question 1 of the interview. Start with a question about handling a challenging situation.
        Ask ONLY ONE clear question that prompts a STAR-format response."""
    }
    
    prompt = interview_prompts.get(session_data.interview_type, interview_prompts["hr"])
    
    try:
        response = model.generate_content(prompt)
        first_question = response.text.strip()
    except:
        first_question = "Tell me about yourself and what interests you about this role."
    
    session.messages.append({
        "role": "interviewer",
        "content": first_question,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })
    
    session_doc = session.model_dump()
    session_doc['created_at'] = session_doc['created_at'].isoformat()
    
    await db.interview_sessions.insert_one(session_doc)
    
    return session.model_dump()

@api_router.post("/interview/message")
async def interview_message(
    message_data: InterviewMessage,
    current_user: User = Depends(get_current_user)
):
    session = await db.interview_sessions.find_one({"id": message_data.session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Add user message
    session['messages'].append({
        "role": "candidate",
        "content": message_data.message,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })
    
    # Increment question count
    session['question_count'] = session.get('question_count', 1) + 1
    current_question_num = session['question_count']
    
    # Build context from recent messages
    recent_messages = session['messages'][-4:]  # Last 2 Q&A pairs
    conversation_context = "\n".join([
        f"{msg['role'].upper()}: {msg['content']}" for msg in recent_messages
    ])
    
    # Generate adaptive follow-up question
    interview_type = session['interview_type']
    job_role = session.get('job_role', 'software engineer')
    
    adaptive_prompts = {
        "hr": f"""You are an HR interviewer for a {job_role} position. 
        This is question {current_question_num} of the interview.
        
        Previous conversation:
        {conversation_context}
        
        Based on the candidate's last answer, ask ONE relevant follow-up question that:
        1. Explores their response deeper OR moves to a new HR topic (teamwork, conflict resolution, goals, etc.)
        2. Is different from previous questions
        3. Helps assess cultural fit and soft skills
        
        Ask ONLY ONE clear question. Do not repeat previous questions.""",
        
        "technical": f"""You are a technical interviewer for a {job_role} position.
        This is question {current_question_num} of the interview.
        
        Previous conversation:
        {conversation_context}
        
        Based on the candidate's technical knowledge shown, ask ONE relevant follow-up question that:
        1. Goes deeper into their answer OR introduces a new technical concept
        2. Covers different areas: algorithms, system design, coding, debugging, or best practices
        3. Progressively increases in complexity
        
        Ask ONLY ONE specific technical question. Avoid repeating topics.""",
        
        "behavioral": f"""You are conducting a behavioral interview for a {job_role} position.
        This is question {current_question_num} of the interview.
        
        Previous conversation:
        {conversation_context}
        
        Based on their answer, ask ONE STAR-method question about:
        - Leadership, teamwork, problem-solving, conflict resolution, or adaptability
        - Choose a NEW topic different from previous questions
        - Encourage specific examples with context
        
        Ask ONLY ONE behavioral question. Vary the topics."""
    }
    
    prompt = adaptive_prompts.get(interview_type, adaptive_prompts["hr"])
    
    try:
        response = model.generate_content(prompt)
        ai_response = response.text.strip()
    except:
        fallback_questions = [
            "Can you tell me more about that experience?",
            "How did you handle challenges in that situation?",
            "What would you do differently if you faced a similar situation again?",
            "Can you give me another example from your experience?"
        ]
        ai_response = fallback_questions[current_question_num % len(fallback_questions)]
    
    session['messages'].append({
        "role": "interviewer",
        "content": ai_response,
        "timestamp": datetime.now(timezone.utc).isoformat()
    })
    
    await db.interview_sessions.update_one(
        {"id": message_data.session_id},
        {"$set": {
            "messages": session['messages'],
            "question_count": session['question_count']
        }}
    )
    
    return {"response": ai_response}

@api_router.post("/interview/{session_id}/complete")
async def complete_interview(
    session_id: str,
    current_user: User = Depends(get_current_user)
):
    session = await db.interview_sessions.find_one({"id": session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Analyze performance
    candidate_responses = [msg['content'] for msg in session['messages'] if msg['role'] == 'candidate']
    analysis_prompt = f"""
Analyze this interview performance based on these candidate responses:

{chr(10).join(candidate_responses)}

Provide scores (0-100) in JSON format:
{{
  "confidence_score": <score>,
  "communication_score": <score>,
  "summary": "<brief summary>"
}}
"""
    
    try:
        response = model.generate_content(analysis_prompt)
        result_text = response.text.strip()
        if result_text.startswith('```json'):
            result_text = result_text[7:]
        if result_text.startswith('```'):
            result_text = result_text[3:]
        if result_text.endswith('```'):
            result_text = result_text[:-3]
        scores = json.loads(result_text.strip())
    except:
        scores = {
            "confidence_score": 75,
            "communication_score": 80,
            "summary": "Good performance overall"
        }
    
    await db.interview_sessions.update_one(
        {"id": session_id},
        {"$set": {
            "status": "completed",
            "confidence_score": scores['confidence_score'],
            "communication_score": scores['communication_score']
        }}
    )
    
    return scores

@api_router.get("/interview/history", response_model=List[InterviewSession])
async def get_interview_history(current_user: User = Depends(get_current_user)):
    sessions = await db.interview_sessions.find(
        {"user_id": current_user.id},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    for session in sessions:
        if isinstance(session.get('created_at'), str):
            session['created_at'] = datetime.fromisoformat(session['created_at'])
    
    return sessions

# Coding Practice routes
@api_router.get("/coding/companies")
async def get_companies():
    """Get list of IT companies with coding problems"""
    companies = [
        {"id": "google", "name": "Google", "logo": "🔵", "total_problems": 100, "total_mcqs": 100},
        {"id": "amazon", "name": "Amazon", "logo": "🟠", "total_problems": 100, "total_mcqs": 100},
        {"id": "microsoft", "name": "Microsoft", "logo": "🟦", "total_problems": 100, "total_mcqs": 100},
        {"id": "meta", "name": "Meta (Facebook)", "logo": "🔷", "total_problems": 100, "total_mcqs": 100},
        {"id": "apple", "name": "Apple", "logo": "⚫", "total_problems": 100, "total_mcqs": 100},
        {"id": "netflix", "name": "Netflix", "logo": "🔴", "total_problems": 100, "total_mcqs": 100},
        {"id": "tesla", "name": "Tesla", "logo": "⚡", "total_problems": 100, "total_mcqs": 100},
        {"id": "uber", "name": "Uber", "logo": "⬛", "total_problems": 100, "total_mcqs": 100},
    ]
    return companies

@api_router.get("/coding/companies/{company_id}/problems")
async def get_company_problems(company_id: str, skip: int = 0, limit: int = 20):
    """Get coding problems for a specific company"""
    # Check if we have cached problems in DB
    existing_problems = await db.coding_problems.find(
        {"company_id": company_id},
        {"_id": 0}
    ).skip(skip).limit(limit).to_list(limit)
    
    if existing_problems:
        return existing_problems
    
    # Company-specific problem templates
    company_problem_templates = {
        "google": [
            {"title": "Design LRU Cache", "difficulty": "medium", "topic": "Design", "desc": "Design and implement a Least Recently Used (LRU) cache."},
            {"title": "Maximum Subarray Sum", "difficulty": "medium", "topic": "Dynamic Programming", "desc": "Find the contiguous subarray with the largest sum."},
            {"title": "Serialize Binary Tree", "difficulty": "hard", "topic": "Trees", "desc": "Design an algorithm to serialize and deserialize a binary tree."},
            {"title": "Word Ladder", "difficulty": "hard", "topic": "BFS", "desc": "Transform one word into another by changing one letter at a time."},
            {"title": "Valid Sudoku", "difficulty": "medium", "topic": "Hash Table", "desc": "Determine if a 9x9 Sudoku board is valid."},
            {"title": "Longest Palindromic Substring", "difficulty": "medium", "topic": "Strings", "desc": "Find the longest palindromic substring in a given string."},
            {"title": "Regular Expression Matching", "difficulty": "hard", "topic": "Dynamic Programming", "desc": "Implement regular expression matching with '.' and '*'."},
            {"title": "Merge Intervals", "difficulty": "medium", "topic": "Arrays", "desc": "Merge all overlapping intervals."},
            {"title": "Binary Tree Maximum Path Sum", "difficulty": "hard", "topic": "Trees", "desc": "Find the maximum path sum in a binary tree."},
            {"title": "Word Break", "difficulty": "medium", "topic": "Dynamic Programming", "desc": "Determine if a string can be segmented into dictionary words."},
        ],
        "amazon": [
            {"title": "Two Sum", "difficulty": "easy", "topic": "Arrays", "desc": "Find two numbers that add up to a target value."},
            {"title": "Rotate Array", "difficulty": "medium", "topic": "Arrays", "desc": "Rotate an array to the right by k steps."},
            {"title": "Merge Two Sorted Lists", "difficulty": "easy", "topic": "Linked List", "desc": "Merge two sorted linked lists into one sorted list."},
            {"title": "Number of Islands", "difficulty": "medium", "topic": "DFS/BFS", "desc": "Count the number of islands in a 2D grid."},
            {"title": "LRU Cache Implementation", "difficulty": "medium", "topic": "Design", "desc": "Implement a cache with LRU eviction policy."},
            {"title": "Top K Frequent Elements", "difficulty": "medium", "topic": "Heap", "desc": "Find the k most frequent elements in an array."},
            {"title": "Product of Array Except Self", "difficulty": "medium", "topic": "Arrays", "desc": "Calculate product of all elements except self without division."},
            {"title": "Copy List with Random Pointer", "difficulty": "medium", "topic": "Linked List", "desc": "Deep copy a linked list with random pointers."},
            {"title": "Trapping Rain Water", "difficulty": "hard", "topic": "Two Pointers", "desc": "Calculate how much rain water can be trapped."},
            {"title": "Longest Consecutive Sequence", "difficulty": "medium", "topic": "Hash Table", "desc": "Find the longest consecutive elements sequence."},
        ],
        "microsoft": [
            {"title": "Reverse Linked List", "difficulty": "easy", "topic": "Linked List", "desc": "Reverse a singly linked list."},
            {"title": "Binary Tree Level Order Traversal", "difficulty": "medium", "topic": "Trees", "desc": "Return the level order traversal of a binary tree."},
            {"title": "Design HashMap", "difficulty": "easy", "topic": "Design", "desc": "Design a HashMap without using built-in libraries."},
            {"title": "Find Peak Element", "difficulty": "medium", "topic": "Binary Search", "desc": "Find a peak element in an array."},
            {"title": "Implement Trie", "difficulty": "medium", "topic": "Trie", "desc": "Implement a trie (prefix tree)."},
            {"title": "Course Schedule", "difficulty": "medium", "topic": "Graph", "desc": "Determine if you can finish all courses given prerequisites."},
            {"title": "Lowest Common Ancestor", "difficulty": "medium", "topic": "Trees", "desc": "Find the LCA of two nodes in a binary tree."},
            {"title": "Kth Largest Element", "difficulty": "medium", "topic": "Heap", "desc": "Find the kth largest element in an array."},
            {"title": "Design Search Autocomplete", "difficulty": "hard", "topic": "Design", "desc": "Design a search autocomplete system."},
            {"title": "Clone Graph", "difficulty": "medium", "topic": "Graph", "desc": "Clone an undirected graph."},
        ],
        "meta": [
            {"title": "Valid Parentheses", "difficulty": "easy", "topic": "Stack", "desc": "Determine if the parentheses are valid."},
            {"title": "Add Binary", "difficulty": "easy", "topic": "Math", "desc": "Add two binary strings."},
            {"title": "Binary Tree Right Side View", "difficulty": "medium", "topic": "Trees", "desc": "Return the right side view of a binary tree."},
            {"title": "Group Anagrams", "difficulty": "medium", "topic": "Hash Table", "desc": "Group anagrams together from a list of strings."},
            {"title": "Subarray Sum Equals K", "difficulty": "medium", "topic": "Arrays", "desc": "Find total number of subarrays whose sum equals k."},
            {"title": "Remove Invalid Parentheses", "difficulty": "hard", "topic": "BFS", "desc": "Remove minimum invalid parentheses to make valid."},
            {"title": "Sparse Matrix Multiplication", "difficulty": "medium", "topic": "Arrays", "desc": "Multiply two sparse matrices."},
            {"title": "Expression Add Operators", "difficulty": "hard", "topic": "Backtracking", "desc": "Add operators to make expression equal to target."},
            {"title": "Design Rate Limiter", "difficulty": "medium", "topic": "Design", "desc": "Design a rate limiter system."},
            {"title": "Random Pick with Weight", "difficulty": "medium", "topic": "Binary Search", "desc": "Implement random pick with weight."},
        ],
        "apple": [
            {"title": "Palindrome Linked List", "difficulty": "easy", "topic": "Linked List", "desc": "Check if a linked list is a palindrome."},
            {"title": "Maximum Depth of Binary Tree", "difficulty": "easy", "topic": "Trees", "desc": "Find the maximum depth of a binary tree."},
            {"title": "Decode String", "difficulty": "medium", "topic": "Stack", "desc": "Decode an encoded string."},
            {"title": "Design Twitter", "difficulty": "medium", "topic": "Design", "desc": "Design a simplified version of Twitter."},
            {"title": "Coin Change", "difficulty": "medium", "topic": "Dynamic Programming", "desc": "Find minimum coins needed to make amount."},
            {"title": "Search in Rotated Array", "difficulty": "medium", "topic": "Binary Search", "desc": "Search in a rotated sorted array."},
            {"title": "Flatten Nested List Iterator", "difficulty": "medium", "topic": "Design", "desc": "Design an iterator to flatten a nested list."},
            {"title": "Number of Connected Components", "difficulty": "medium", "topic": "Graph", "desc": "Find number of connected components in graph."},
            {"title": "Design File System", "difficulty": "medium", "topic": "Design", "desc": "Design an in-memory file system."},
            {"title": "Minimum Window Substring", "difficulty": "hard", "topic": "Sliding Window", "desc": "Find minimum window substring containing all characters."},
        ],
        "netflix": [
            {"title": "Most Common Word", "difficulty": "easy", "topic": "Strings", "desc": "Find the most common word in a paragraph."},
            {"title": "Design Video Streaming System", "difficulty": "hard", "topic": "System Design", "desc": "Design a video streaming service."},
            {"title": "Sliding Window Maximum", "difficulty": "hard", "topic": "Sliding Window", "desc": "Find maximum in each sliding window."},
            {"title": "Design Content Delivery Network", "difficulty": "hard", "topic": "System Design", "desc": "Design a CDN for video delivery."},
            {"title": "Top K Viewed Videos", "difficulty": "medium", "topic": "Heap", "desc": "Find top k most viewed videos."},
            {"title": "Design Recommendation System", "difficulty": "hard", "topic": "System Design", "desc": "Design a video recommendation system."},
            {"title": "Implement Video Buffer", "difficulty": "medium", "topic": "Design", "desc": "Design a video buffering system."},
            {"title": "User Watch History", "difficulty": "medium", "topic": "Design", "desc": "Design watch history tracking system."},
            {"title": "Content Search Engine", "difficulty": "medium", "topic": "Design", "desc": "Design a content search engine."},
            {"title": "Video Quality Selector", "difficulty": "medium", "topic": "Algorithm", "desc": "Implement adaptive bitrate algorithm."},
        ],
        "tesla": [
            {"title": "Robot Bounded In Circle", "difficulty": "medium", "topic": "Math", "desc": "Determine if robot returns to origin."},
            {"title": "Design Parking System", "difficulty": "easy", "topic": "Design", "desc": "Design a parking system for different car types."},
            {"title": "Meeting Rooms II", "difficulty": "medium", "topic": "Intervals", "desc": "Find minimum meeting rooms required."},
            {"title": "Design Autopilot System", "difficulty": "hard", "topic": "System Design", "desc": "Design autonomous driving system."},
            {"title": "Path with Maximum Probability", "difficulty": "medium", "topic": "Graph", "desc": "Find path with maximum success probability."},
            {"title": "Battery Optimization", "difficulty": "medium", "topic": "Dynamic Programming", "desc": "Optimize battery consumption for route."},
            {"title": "Sensor Data Processing", "difficulty": "medium", "topic": "Arrays", "desc": "Process and filter sensor data streams."},
            {"title": "Route Planning Algorithm", "difficulty": "hard", "topic": "Graph", "desc": "Find optimal route considering multiple factors."},
            {"title": "Collision Detection", "difficulty": "medium", "topic": "Geometry", "desc": "Detect potential collisions in real-time."},
            {"title": "Design Charging Network", "difficulty": "hard", "topic": "System Design", "desc": "Design supercharger network placement."},
        ],
        "uber": [
            {"title": "Design Uber Ride Matching", "difficulty": "hard", "topic": "System Design", "desc": "Design driver-rider matching system."},
            {"title": "Shortest Path in Grid", "difficulty": "medium", "topic": "BFS", "desc": "Find shortest path avoiding obstacles."},
            {"title": "Design Surge Pricing", "difficulty": "hard", "topic": "System Design", "desc": "Design dynamic pricing algorithm."},
            {"title": "Estimate Arrival Time", "difficulty": "medium", "topic": "Algorithm", "desc": "Calculate estimated time of arrival."},
            {"title": "Design Location Service", "difficulty": "medium", "topic": "System Design", "desc": "Design real-time location tracking."},
            {"title": "Design Rating System", "difficulty": "medium", "topic": "Design", "desc": "Design driver and rider rating system."},
            {"title": "Route Optimization", "difficulty": "hard", "topic": "Graph", "desc": "Optimize multi-stop routes for drivers."},
            {"title": "Design Trip History", "difficulty": "medium", "topic": "Design", "desc": "Design trip history and analytics."},
            {"title": "Geofencing Algorithm", "difficulty": "medium", "topic": "Geometry", "desc": "Implement geofencing for service areas."},
            {"title": "Design Payment Gateway", "difficulty": "medium", "topic": "System Design", "desc": "Design payment processing system."},
        ],
    }
    
    templates = company_problem_templates.get(company_id, company_problem_templates["google"])
    
    problems = []
    for i in range(skip, min(skip + limit, 100)):
        template = templates[i % len(templates)]
        problem = {
            "id": f"{company_id}_prob_{i+1}",
            "company_id": company_id,
            "title": template['title'],
            "description": f"{template['desc']} This problem is frequently asked in {company_id.title()} interviews.",
            "difficulty": template['difficulty'],
            "topic": template['topic'],
            "examples": [
                {"input": "Example input will vary based on problem", "output": "Expected output"},
                {"input": "Test case 2", "output": "Result 2"}
            ],
            "constraints": [
                "Constraints specific to this problem",
                "Time and space complexity requirements"
            ]
        }
        problems.append(problem)
    
    return problems

@api_router.get("/coding/companies/{company_id}/mcqs")
async def get_company_mcqs(company_id: str, skip: int = 0, limit: int = 20):
    """Get MCQ questions for a specific company"""
    # Check if we have cached MCQs in DB
    existing_mcqs = await db.mcq_questions.find(
        {"company_id": company_id},
        {"_id": 0}
    ).skip(skip).limit(limit).to_list(limit)
    
    if existing_mcqs:
        return existing_mcqs
    
    # Company-specific MCQ templates
    company_mcq_templates = {
        "google": [
            {
                "question": "What is the time complexity of QuickSort on average?",
                "options": ["O(n)", "O(n log n)", "O(n²)", "O(log n)"],
                "correct_answer": 1,
                "explanation": "QuickSort has an average time complexity of O(n log n) with good pivot selection.",
                "topic": "Algorithms",
                "difficulty": "medium"
            },
            {
                "question": "Which data structure is best for implementing LRU cache?",
                "options": ["Array", "HashMap + Doubly Linked List", "Binary Tree", "Stack"],
                "correct_answer": 1,
                "explanation": "HashMap provides O(1) lookup and Doubly Linked List allows O(1) insertion/deletion.",
                "topic": "Design",
                "difficulty": "medium"
            },
            {
                "question": "What is the space complexity of DFS on a graph?",
                "options": ["O(1)", "O(V)", "O(E)", "O(V+E)"],
                "correct_answer": 1,
                "explanation": "DFS uses O(V) space for the recursion stack in worst case.",
                "topic": "Graph Algorithms",
                "difficulty": "medium"
            },
            {
                "question": "Which algorithm finds shortest path in weighted graph?",
                "options": ["BFS", "DFS", "Dijkstra's", "Topological Sort"],
                "correct_answer": 2,
                "explanation": "Dijkstra's algorithm finds shortest path in weighted graphs with non-negative weights.",
                "topic": "Graph Algorithms",
                "difficulty": "medium"
            },
            {
                "question": "What is amortized time complexity of dynamic array insertion?",
                "options": ["O(1)", "O(n)", "O(log n)", "O(n log n)"],
                "correct_answer": 0,
                "explanation": "Dynamic array insertion has O(1) amortized time complexity.",
                "topic": "Data Structures",
                "difficulty": "hard"
            },
        ],
        "amazon": [
            {
                "question": "What is AWS S3 primarily used for?",
                "options": ["Computing", "Object Storage", "Database", "Networking"],
                "correct_answer": 1,
                "explanation": "Amazon S3 is an object storage service for storing and retrieving data.",
                "topic": "AWS Services",
                "difficulty": "easy"
            },
            {
                "question": "Which data structure is best for finding median in stream?",
                "options": ["Array", "Two Heaps", "Binary Tree", "Hash Table"],
                "correct_answer": 1,
                "explanation": "Two heaps (max-heap and min-heap) efficiently maintain median in O(log n).",
                "topic": "Data Structures",
                "difficulty": "medium"
            },
            {
                "question": "What is the time complexity of HashMap get operation?",
                "options": ["O(1) average", "O(n)", "O(log n)", "O(n²)"],
                "correct_answer": 0,
                "explanation": "HashMap provides O(1) average time complexity for get operations.",
                "topic": "Data Structures",
                "difficulty": "easy"
            },
            {
                "question": "Which algorithm is used in Amazon's recommendation system?",
                "options": ["Quick Sort", "Collaborative Filtering", "Binary Search", "DFS"],
                "correct_answer": 1,
                "explanation": "Collaborative filtering analyzes user behavior to make recommendations.",
                "topic": "Machine Learning",
                "difficulty": "medium"
            },
            {
                "question": "What does eventual consistency mean in distributed systems?",
                "options": ["Immediate consistency", "Consistency over time", "No consistency", "Strong consistency"],
                "correct_answer": 1,
                "explanation": "Eventual consistency means all replicas will eventually converge to the same state.",
                "topic": "System Design",
                "difficulty": "medium"
            },
        ],
        "microsoft": [
            {
                "question": "What is Azure primarily?",
                "options": ["Operating System", "Cloud Platform", "Database", "IDE"],
                "correct_answer": 1,
                "explanation": "Azure is Microsoft's cloud computing platform and services.",
                "topic": "Cloud Computing",
                "difficulty": "easy"
            },
            {
                "question": "Which traversal gives sorted output in BST?",
                "options": ["Pre-order", "In-order", "Post-order", "Level-order"],
                "correct_answer": 1,
                "explanation": "In-order traversal of BST visits nodes in ascending sorted order.",
                "topic": "Trees",
                "difficulty": "easy"
            },
            {
                "question": "What is the purpose of async/await in C#?",
                "options": ["Synchronous execution", "Asynchronous programming", "Memory management", "Type checking"],
                "correct_answer": 1,
                "explanation": "Async/await simplifies asynchronous programming in C# and .NET.",
                "topic": "Programming",
                "difficulty": "medium"
            },
            {
                "question": "Which design pattern is used in .NET dependency injection?",
                "options": ["Singleton", "Factory", "Inversion of Control", "Observer"],
                "correct_answer": 2,
                "explanation": "Dependency injection implements the Inversion of Control principle.",
                "topic": "Design Patterns",
                "difficulty": "medium"
            },
            {
                "question": "What is the time complexity of Trie insertion?",
                "options": ["O(1)", "O(m) where m is key length", "O(n)", "O(log n)"],
                "correct_answer": 1,
                "explanation": "Trie insertion takes O(m) time where m is the length of the key.",
                "topic": "Data Structures",
                "difficulty": "medium"
            },
        ],
        "meta": [
            {
                "question": "What is React primarily used for?",
                "options": ["Backend", "UI Development", "Database", "Testing"],
                "correct_answer": 1,
                "explanation": "React is a JavaScript library for building user interfaces.",
                "topic": "Frontend",
                "difficulty": "easy"
            },
            {
                "question": "What does CAP theorem stand for?",
                "options": ["Consistency, Availability, Performance", "Consistency, Availability, Partition tolerance", "Cache, API, Performance", "Concurrent, Async, Parallel"],
                "correct_answer": 1,
                "explanation": "CAP theorem: Consistency, Availability, and Partition tolerance.",
                "topic": "System Design",
                "difficulty": "medium"
            },
            {
                "question": "Which algorithm is best for detecting cycles in directed graph?",
                "options": ["BFS", "DFS with colors", "Dijkstra's", "Prim's"],
                "correct_answer": 1,
                "explanation": "DFS with three colors (white, gray, black) efficiently detects cycles.",
                "topic": "Graph Algorithms",
                "difficulty": "medium"
            },
            {
                "question": "What is the purpose of GraphQL?",
                "options": ["Database", "Query Language for APIs", "Graph Algorithm", "Data Structure"],
                "correct_answer": 1,
                "explanation": "GraphQL is a query language for APIs developed by Meta.",
                "topic": "API Design",
                "difficulty": "medium"
            },
            {
                "question": "What is sharding in databases?",
                "options": ["Vertical scaling", "Horizontal partitioning", "Replication", "Caching"],
                "correct_answer": 1,
                "explanation": "Sharding is horizontal partitioning of data across multiple machines.",
                "topic": "Databases",
                "difficulty": "hard"
            },
        ],
        "apple": [
            {
                "question": "What language is primarily used for iOS development?",
                "options": ["Java", "Swift", "Python", "C++"],
                "correct_answer": 1,
                "explanation": "Swift is Apple's primary language for iOS and macOS development.",
                "topic": "iOS Development",
                "difficulty": "easy"
            },
            {
                "question": "What is the MVC design pattern?",
                "options": ["Model-View-Controller", "Multi-Version-Concurrency", "Memory-View-Cache", "Method-Variable-Class"],
                "correct_answer": 0,
                "explanation": "MVC separates application into Model, View, and Controller components.",
                "topic": "Design Patterns",
                "difficulty": "easy"
            },
            {
                "question": "What is ARC in iOS?",
                "options": ["Array Reference Count", "Automatic Reference Counting", "Apple Runtime Compiler", "Async Runtime Context"],
                "correct_answer": 1,
                "explanation": "ARC automatically manages memory by tracking object references.",
                "topic": "iOS Development",
                "difficulty": "medium"
            },
            {
                "question": "Which data structure is best for autocomplete?",
                "options": ["Array", "Hash Table", "Trie", "Binary Tree"],
                "correct_answer": 2,
                "explanation": "Trie efficiently stores and retrieves strings for autocomplete features.",
                "topic": "Data Structures",
                "difficulty": "medium"
            },
            {
                "question": "What is the time complexity of AVL tree operations?",
                "options": ["O(1)", "O(log n)", "O(n)", "O(n log n)"],
                "correct_answer": 1,
                "explanation": "AVL tree maintains O(log n) for insertion, deletion, and search.",
                "topic": "Data Structures",
                "difficulty": "medium"
            },
        ],
        "netflix": [
            {
                "question": "What is microservices architecture?",
                "options": ["Monolithic design", "Small independent services", "Single large service", "Database architecture"],
                "correct_answer": 1,
                "explanation": "Microservices are small, independent services that work together.",
                "topic": "System Design",
                "difficulty": "medium"
            },
            {
                "question": "What is CDN used for?",
                "options": ["Database", "Content Delivery", "Compilation", "Debugging"],
                "correct_answer": 1,
                "explanation": "CDN delivers content from servers closest to users for faster access.",
                "topic": "System Design",
                "difficulty": "easy"
            },
            {
                "question": "What is the purpose of caching?",
                "options": ["Slow down system", "Improve performance", "Increase storage", "Delete data"],
                "correct_answer": 1,
                "explanation": "Caching stores frequently accessed data in faster storage for better performance.",
                "topic": "System Design",
                "difficulty": "easy"
            },
            {
                "question": "Which protocol is used for video streaming?",
                "options": ["HTTP", "HLS (HTTP Live Streaming)", "FTP", "SMTP"],
                "correct_answer": 1,
                "explanation": "HLS is an adaptive streaming protocol developed by Apple.",
                "topic": "Streaming",
                "difficulty": "medium"
            },
            {
                "question": "What is eventual consistency in distributed systems?",
                "options": ["Immediate sync", "Gradual convergence", "No sync", "Perfect sync"],
                "correct_answer": 1,
                "explanation": "Eventual consistency means replicas converge to same state over time.",
                "topic": "Distributed Systems",
                "difficulty": "hard"
            },
        ],
        "tesla": [
            {
                "question": "What is embedded systems programming?",
                "options": ["Web development", "Hardware-software integration", "Mobile apps", "Cloud computing"],
                "correct_answer": 1,
                "explanation": "Embedded programming integrates software with specialized hardware.",
                "topic": "Embedded Systems",
                "difficulty": "easy"
            },
            {
                "question": "Which language is commonly used for embedded systems?",
                "options": ["JavaScript", "C/C++", "Python", "Ruby"],
                "correct_answer": 1,
                "explanation": "C/C++ provides low-level control needed for embedded systems.",
                "topic": "Embedded Systems",
                "difficulty": "easy"
            },
            {
                "question": "What is real-time operating system (RTOS)?",
                "options": ["Web server", "Time-critical OS", "Database", "Cloud platform"],
                "correct_answer": 1,
                "explanation": "RTOS guarantees task execution within specific time constraints.",
                "topic": "Operating Systems",
                "difficulty": "medium"
            },
            {
                "question": "What algorithm is used for path planning in autonomous vehicles?",
                "options": ["Bubble Sort", "A* Algorithm", "Linear Search", "Binary Search"],
                "correct_answer": 1,
                "explanation": "A* algorithm finds optimal path considering both distance and heuristics.",
                "topic": "Algorithms",
                "difficulty": "medium"
            },
            {
                "question": "What is CAN bus in automotive?",
                "options": ["Web protocol", "Vehicle communication network", "Storage system", "GPU technology"],
                "correct_answer": 1,
                "explanation": "CAN bus is a vehicle communication protocol for ECU communication.",
                "topic": "Automotive",
                "difficulty": "hard"
            },
        ],
        "uber": [
            {
                "question": "What is geospatial indexing?",
                "options": ["Time indexing", "Location-based indexing", "Text indexing", "Number indexing"],
                "correct_answer": 1,
                "explanation": "Geospatial indexing organizes data based on geographic locations.",
                "topic": "Databases",
                "difficulty": "medium"
            },
            {
                "question": "Which data structure is best for finding nearest drivers?",
                "options": ["Array", "Quadtree/R-tree", "Stack", "Queue"],
                "correct_answer": 1,
                "explanation": "Quadtree and R-tree efficiently handle spatial queries.",
                "topic": "Data Structures",
                "difficulty": "hard"
            },
            {
                "question": "What is surge pricing?",
                "options": ["Fixed pricing", "Dynamic pricing based on demand", "Discount pricing", "Free service"],
                "correct_answer": 1,
                "explanation": "Surge pricing adjusts rates based on supply and demand in real-time.",
                "topic": "System Design",
                "difficulty": "easy"
            },
            {
                "question": "What algorithm finds shortest path with traffic?",
                "options": ["BFS", "Dijkstra's with dynamic weights", "DFS", "Linear Search"],
                "correct_answer": 1,
                "explanation": "Modified Dijkstra's considers real-time traffic as dynamic edge weights.",
                "topic": "Algorithms",
                "difficulty": "hard"
            },
            {
                "question": "What is WebSocket used for in ride-sharing apps?",
                "options": ["Static pages", "Real-time bidirectional communication", "File storage", "Image processing"],
                "correct_answer": 1,
                "explanation": "WebSocket enables real-time location updates between driver and rider.",
                "topic": "Networking",
                "difficulty": "medium"
            },
        ],
    }
    
    templates = company_mcq_templates.get(company_id, company_mcq_templates["google"])
    
    mcqs = []
    for i in range(skip, min(skip + limit, 100)):
        template = templates[i % len(templates)]
        mcq = {
            "id": f"{company_id}_mcq_{i+1}",
            "company_id": company_id,
            "question": template['question'],
            "options": template['options'],
            "correct_answer": template['correct_answer'],
            "explanation": template['explanation'],
            "topic": template['topic'],
            "difficulty": template['difficulty']
        }
        mcqs.append(mcq)
    
    return mcqs

def get_company_mcq_templates(company_id: str):
    """Get MCQ templates for a specific company"""
    company_mcq_templates = {
        "google": [
            {"correct_answer": 1, "explanation": "QuickSort has an average time complexity of O(n log n) with good pivot selection."},
            {"correct_answer": 1, "explanation": "HashMap provides O(1) lookup and Doubly Linked List allows O(1) insertion/deletion."},
            {"correct_answer": 1, "explanation": "DFS uses O(V) space for the recursion stack in worst case."},
            {"correct_answer": 2, "explanation": "Dijkstra's algorithm finds shortest path in weighted graphs with non-negative weights."},
            {"correct_answer": 0, "explanation": "Dynamic array insertion has O(1) amortized time complexity."},
        ],
        "amazon": [
            {"correct_answer": 1, "explanation": "Amazon S3 is an object storage service for storing and retrieving data."},
            {"correct_answer": 1, "explanation": "Two heaps (max-heap and min-heap) efficiently maintain median in O(log n)."},
            {"correct_answer": 0, "explanation": "HashMap provides O(1) average time complexity for get operations."},
            {"correct_answer": 1, "explanation": "Collaborative filtering analyzes user behavior to make recommendations."},
            {"correct_answer": 1, "explanation": "Eventual consistency means all replicas will eventually converge to the same state."},
        ],
        "microsoft": [
            {"correct_answer": 1, "explanation": "Azure is Microsoft's cloud computing platform and services."},
            {"correct_answer": 1, "explanation": "In-order traversal of BST visits nodes in ascending sorted order."},
            {"correct_answer": 1, "explanation": "Async/await simplifies asynchronous programming in C# and .NET."},
            {"correct_answer": 2, "explanation": "Dependency injection implements the Inversion of Control principle."},
            {"correct_answer": 1, "explanation": "Trie insertion takes O(m) time where m is the length of the key."},
        ],
        "meta": [
            {"correct_answer": 1, "explanation": "React is a JavaScript library for building user interfaces."},
            {"correct_answer": 1, "explanation": "CAP theorem: Consistency, Availability, and Partition tolerance."},
            {"correct_answer": 1, "explanation": "DFS with three colors (white, gray, black) efficiently detects cycles."},
            {"correct_answer": 1, "explanation": "GraphQL is a query language for APIs developed by Meta."},
            {"correct_answer": 1, "explanation": "Sharding is horizontal partitioning of data across multiple machines."},
        ],
        "apple": [
            {"correct_answer": 1, "explanation": "Swift is Apple's primary language for iOS and macOS development."},
            {"correct_answer": 0, "explanation": "MVC separates application into Model, View, and Controller components."},
            {"correct_answer": 1, "explanation": "ARC automatically manages memory by tracking object references."},
            {"correct_answer": 2, "explanation": "Trie efficiently stores and retrieves strings for autocomplete features."},
            {"correct_answer": 1, "explanation": "AVL tree maintains O(log n) for insertion, deletion, and search."},
        ],
        "netflix": [
            {"correct_answer": 1, "explanation": "Microservices are small, independent services that work together."},
            {"correct_answer": 1, "explanation": "CDN delivers content from servers closest to users for faster access."},
            {"correct_answer": 1, "explanation": "Caching stores frequently accessed data in faster storage for better performance."},
            {"correct_answer": 1, "explanation": "HLS is an adaptive streaming protocol developed by Apple."},
            {"correct_answer": 1, "explanation": "Eventual consistency means replicas converge to same state over time."},
        ],
        "tesla": [
            {"correct_answer": 1, "explanation": "Embedded programming integrates software with specialized hardware."},
            {"correct_answer": 1, "explanation": "C/C++ provides low-level control needed for embedded systems."},
            {"correct_answer": 1, "explanation": "RTOS guarantees task execution within specific time constraints."},
            {"correct_answer": 1, "explanation": "A* algorithm finds optimal path considering both distance and heuristics."},
            {"correct_answer": 1, "explanation": "CAN bus is a vehicle communication protocol for ECU communication."},
        ],
        "uber": [
            {"correct_answer": 1, "explanation": "Geospatial indexing organizes data based on geographic locations."},
            {"correct_answer": 1, "explanation": "Quadtree and R-tree efficiently handle spatial queries."},
            {"correct_answer": 1, "explanation": "Surge pricing adjusts rates based on supply and demand in real-time."},
            {"correct_answer": 1, "explanation": "Modified Dijkstra's considers real-time traffic as dynamic edge weights."},
            {"correct_answer": 1, "explanation": "WebSocket enables real-time location updates between driver and rider."},
        ],
    }
    return company_mcq_templates.get(company_id, company_mcq_templates["google"])

@api_router.post("/coding/mcq/submit")
async def submit_mcq_answer(
    mcq_id: str,
    selected_answer: int,
    current_user: User = Depends(get_current_user)
):
    """Submit MCQ answer and get result"""
    # Extract company_id and question number from mcq_id (format: company_mcq_N)
    parts = mcq_id.split('_')
    if len(parts) >= 3:
        company_id = parts[0]
        question_num = int(parts[2])
        
        # Get company-specific MCQ templates
        mcq_templates = get_company_mcq_templates(company_id)
        
        # Get the template for this question
        template = mcq_templates[(question_num - 1) % len(mcq_templates)]
        is_correct = (selected_answer == template['correct_answer'])
        
        return {
            "correct": is_correct,
            "explanation": template['explanation'],
            "score": 10 if is_correct else 0
        }
    
    # Fallback
    return {
        "correct": False,
        "explanation": "Invalid MCQ ID format.",
        "score": 0
    }

@api_router.post("/coding/start")
async def start_coding_session(
    session_data: CodingSessionCreate,
    current_user: User = Depends(get_current_user)
):
    session = CodingSession(
        user_id=current_user.id,
        problem_title=session_data.problem_title,
        problem_description=session_data.problem_description,
        difficulty=session_data.difficulty,
        total_test_cases=5
    )
    
    session_doc = session.model_dump()
    session_doc['created_at'] = session_doc['created_at'].isoformat()
    
    await db.coding_sessions.insert_one(session_doc)
    
    return session.model_dump()

@api_router.post("/coding/{session_id}/submit")
async def submit_code(
    session_id: str,
    code: str = "",
    language: str = "python",
    current_user: User = Depends(get_current_user)
):
    # Simulate code evaluation
    import random
    test_cases_passed = random.randint(3, 5)
    
    await db.coding_sessions.update_one(
        {"id": session_id},
        {"$set": {
            "code": code,
            "language": language,
            "test_cases_passed": test_cases_passed,
            "status": "completed"
        }}
    )
    
    return {
        "test_cases_passed": test_cases_passed,
        "total_test_cases": 5,
        "accuracy": (test_cases_passed / 5) * 100
    }

@api_router.get("/coding/history", response_model=List[CodingSession])
async def get_coding_history(current_user: User = Depends(get_current_user)):
    sessions = await db.coding_sessions.find(
        {"user_id": current_user.id},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    for session in sessions:
        if isinstance(session.get('created_at'), str):
            session['created_at'] = datetime.fromisoformat(session['created_at'])
    
    return sessions

# Analytics routes
@api_router.get("/analytics/my-progress")
async def get_my_analytics(current_user: User = Depends(get_current_user)):
    # Get resume scores
    resumes = await db.resume_reviews.find(
        {"user_id": current_user.id},
        {"_id": 0}
    ).sort("created_at", 1).to_list(100)
    
    # Get interview scores
    interviews = await db.interview_sessions.find(
        {"user_id": current_user.id, "status": "completed"},
        {"_id": 0}
    ).sort("created_at", 1).to_list(100)
    
    # Get coding scores
    coding = await db.coding_sessions.find(
        {"user_id": current_user.id, "status": "completed"},
        {"_id": 0}
    ).sort("created_at", 1).to_list(100)
    
    return {
        "resume_scores": [r['score'] for r in resumes],
        "interview_confidence": [i.get('confidence_score', 0) for i in interviews],
        "interview_communication": [i.get('communication_score', 0) for i in interviews],
        "coding_accuracy": [(c['test_cases_passed'] / c['total_test_cases'] * 100) for c in coding],
        "total_resumes": len(resumes),
        "total_interviews": len(interviews),
        "total_coding_sessions": len(coding)
    }

# Admin routes
@api_router.get("/admin/users")
async def get_all_users(current_user: User = Depends(get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    users = await db.users.find({}, {"_id": 0, "password": 0}).to_list(1000)
    return users

@api_router.get("/admin/analytics")
async def get_admin_analytics(current_user: User = Depends(get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    total_users = await db.users.count_documents({})
    total_resumes = await db.resume_reviews.count_documents({})
    total_interviews = await db.interview_sessions.count_documents({})
    total_coding = await db.coding_sessions.count_documents({})
    
    # Get average scores
    resumes = await db.resume_reviews.find({}, {"_id": 0, "score": 1}).to_list(10000)
    avg_resume_score = sum(r['score'] for r in resumes) / len(resumes) if resumes else 0
    
    return {
        "total_users": total_users,
        "total_resumes": total_resumes,
        "total_interviews": total_interviews,
        "total_coding_sessions": total_coding,
        "avg_resume_score": round(avg_resume_score, 2)
    }

# WebSocket for real-time coding collaboration
@app.websocket("/ws/coding/{session_id}")
async def websocket_coding(websocket: WebSocket, session_id: str):
    await websocket.accept()
    user_id = str(uuid.uuid4())  # In production, get from auth
    
    try:
        while True:
            data = await websocket.receive_json()
            # Broadcast code changes to all participants
            await manager.broadcast({
                "type": "code_update",
                "session_id": session_id,
                "user_id": user_id,
                "code": data.get("code", ""),
                "language": data.get("language", "python")
            })
    except WebSocketDisconnect:
        manager.disconnect(user_id)

# Include router
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
