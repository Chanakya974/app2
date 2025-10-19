import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './ui/card';
import { Button } from './ui/button';
import { toast } from 'sonner';
import { ArrowLeft, Code as CodeIcon, Play, CheckCircle, BookOpen, ChevronLeft, ChevronRight } from 'lucide-react';
import Editor from '@monaco-editor/react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const CodingPractice = ({ user }) => {
  const navigate = useNavigate();
  
  // Company and tab state
  const [companies, setCompanies] = useState([]);
  const [selectedCompany, setSelectedCompany] = useState(null);
  const [activeTab, setActiveTab] = useState('problems'); // 'problems' or 'mcqs'
  
  // Problems state
  const [problems, setProblems] = useState([]);
  const [selectedProblem, setSelectedProblem] = useState(null);
  const [code, setCode] = useState('# Write your solution here\n');
  const [language, setLanguage] = useState('python');
  const [session, setSession] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [problemsPage, setProblemsPage] = useState(0);
  
  // MCQs state
  const [mcqs, setMcqs] = useState([]);
  const [selectedMCQ, setSelectedMCQ] = useState(null);
  const [selectedAnswer, setSelectedAnswer] = useState(null);
  const [mcqResult, setMcqResult] = useState(null);
  const [mcqsPage, setMcqsPage] = useState(0);
  
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetchCompanies();
  }, []);

  useEffect(() => {
    if (selectedCompany) {
      if (activeTab === 'problems') {
        fetchProblems();
      } else {
        fetchMCQs();
      }
    }
  }, [selectedCompany, activeTab, problemsPage, mcqsPage]);

  const fetchCompanies = async () => {
    try {
      const response = await axios.get(`${API}/coding/companies`);
      setCompanies(response.data);
      if (response.data.length > 0) {
        setSelectedCompany(response.data[0]);
      }
    } catch (error) {
      toast.error('Failed to fetch companies');
    }
  };

  const fetchProblems = async () => {
    if (!selectedCompany) return;
    setLoading(true);
    try {
      const response = await axios.get(
        `${API}/coding/companies/${selectedCompany.id}/problems?skip=${problemsPage * 20}&limit=20`
      );
      setProblems(response.data);
    } catch (error) {
      toast.error('Failed to fetch problems');
    }
    setLoading(false);
  };

  const fetchMCQs = async () => {
    if (!selectedCompany) return;
    setLoading(true);
    try {
      const response = await axios.get(
        `${API}/coding/companies/${selectedCompany.id}/mcqs?skip=${mcqsPage * 20}&limit=20`
      );
      setMcqs(response.data);
    } catch (error) {
      toast.error('Failed to fetch MCQs');
    }
    setLoading(false);
  };

  const startSession = async (problem) => {
    try {
      const response = await axios.post(`${API}/coding/start`, {
        user_id: user.id,
        problem_title: problem.title,
        problem_description: problem.description,
        difficulty: problem.difficulty
      });
      setSession(response.data);
      setSelectedProblem(problem);
      setResult(null);
      setCode('# Write your solution here\n');
      toast.success('Coding session started!');
    } catch (error) {
      toast.error('Failed to start session');
    }
  };

  const submitCode = async () => {
    if (!session) return;

    setSubmitting(true);
    try {
      const response = await axios.post(`${API}/coding/${session.id}/submit`, null, {
        params: { code, language }
      });
      setResult(response.data);
      toast.success(`Passed ${response.data.test_cases_passed}/${response.data.total_test_cases} test cases!`);
    } catch (error) {
      toast.error('Submission failed');
    }
    setSubmitting(false);
  };

  const submitMCQAnswer = async () => {
    if (!selectedMCQ || selectedAnswer === null) {
      toast.error('Please select an answer');
      return;
    }

    setSubmitting(true);
    try {
      const response = await axios.post(`${API}/coding/mcq/submit`, null, {
        params: {
          mcq_id: selectedMCQ.id,
          selected_answer: selectedAnswer
        }
      });
      setMcqResult(response.data);
      if (response.data.correct) {
        toast.success('Correct answer! 🎉');
      } else {
        toast.error('Incorrect answer. Try again!');
      }
    } catch (error) {
      toast.error('Submission failed');
    }
    setSubmitting(false);
  };

  const selectMCQ = (mcq) => {
    setSelectedMCQ(mcq);
    setSelectedAnswer(null);
    setMcqResult(null);
  };

  const handleCompanyChange = (company) => {
    setSelectedCompany(company);
    setSelectedProblem(null);
    setSelectedMCQ(null);
    setResult(null);
    setMcqResult(null);
    setProblemsPage(0);
    setMcqsPage(0);
  };

  const handleTabChange = (tab) => {
    setActiveTab(tab);
    setSelectedProblem(null);
    setSelectedMCQ(null);
    setResult(null);
    setMcqResult(null);
  };

  const getDifficultyColor = (difficulty) => {
    switch (difficulty) {
      case 'easy':
        return 'text-green-400';
      case 'medium':
        return 'text-yellow-400';
      case 'hard':
        return 'text-red-400';
      default:
        return 'text-white';
    }
  };

  return (
    <div className="min-h-screen p-6" data-testid="coding-practice-page">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6 animate-fade-in">
          <div className="flex items-center gap-4">
            <Button
              onClick={() => navigate('/dashboard')}
              variant="outline"
              className="border-white/30 text-white hover:bg-white/10"
              data-testid="back-button"
            >
              <ArrowLeft className="w-4 h-4 mr-2" />
              Back
            </Button>
            <div>
              <h1 className="text-4xl font-bold text-white">Coding Practice</h1>
              <p className="text-white/70">Company-based coding problems and MCQs</p>
            </div>
          </div>
        </div>

        {/* Company Selector */}
        <Card className="glass-effect border-white/20 mb-6" data-testid="company-selector">
          <CardHeader>
            <CardTitle className="text-white">Select Company</CardTitle>
            <CardDescription className="text-white/70">
              Choose a company to practice their interview questions
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-8 gap-4">
              {companies.map((company) => (
                <div
                  key={company.id}
                  onClick={() => handleCompanyChange(company)}
                  className={`p-4 rounded-lg cursor-pointer transition-all text-center ${
                    selectedCompany?.id === company.id
                      ? 'bg-white/20 ring-2 ring-white/50'
                      : 'bg-white/5 hover:bg-white/10'
                  }`}
                  data-testid={`company-${company.id}`}
                >
                  <div className="text-4xl mb-2">{company.logo}</div>
                  <p className="text-white text-sm font-semibold">{company.name}</p>
                  <p className="text-white/50 text-xs mt-1">
                    {company.total_problems} Problems
                  </p>
                  <p className="text-white/50 text-xs">
                    {company.total_mcqs} MCQs
                  </p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        {selectedCompany && (
          <>
            {/* Tab Selector */}
            <div className="flex gap-4 mb-6">
              <Button
                onClick={() => handleTabChange('problems')}
                className={`${
                  activeTab === 'problems'
                    ? 'bg-white text-purple-600'
                    : 'bg-white/10 text-white hover:bg-white/20'
                }`}
                data-testid="problems-tab"
              >
                <CodeIcon className="w-4 h-4 mr-2" />
                Coding Problems ({selectedCompany.total_problems})
              </Button>
              <Button
                onClick={() => handleTabChange('mcqs')}
                className={`${
                  activeTab === 'mcqs'
                    ? 'bg-white text-purple-600'
                    : 'bg-white/10 text-white hover:bg-white/20'
                }`}
                data-testid="mcqs-tab"
              >
                <BookOpen className="w-4 h-4 mr-2" />
                MCQs ({selectedCompany.total_mcqs})
              </Button>
            </div>

            {/* Coding Problems Tab */}
            {activeTab === 'problems' && (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                {/* Problems List */}
                <div className="lg:col-span-1">
                  <Card className="glass-effect border-white/20" data-testid="problems-list">
                    <CardHeader>
                      <CardTitle className="text-white">Problems</CardTitle>
                      <CardDescription className="text-white/70">
                        Page {problemsPage + 1} of {Math.ceil(selectedCompany.total_problems / 20)}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      {loading ? (
                        <p className="text-white/70 text-center py-4">Loading...</p>
                      ) : (
                        problems.map((problem) => (
                          <div
                            key={problem.id}
                            className={`p-4 rounded-lg cursor-pointer transition-colors ${
                              selectedProblem?.id === problem.id
                                ? 'bg-white/20'
                                : 'bg-white/5 hover:bg-white/10'
                            }`}
                            onClick={() => startSession(problem)}
                            data-testid={`problem-${problem.id}`}
                          >
                            <div className="flex items-center justify-between mb-2">
                              <h3 className="text-white font-semibold text-sm">{problem.title}</h3>
                              <span className={`text-xs font-bold ${getDifficultyColor(problem.difficulty)}`}>
                                {problem.difficulty.toUpperCase()}
                              </span>
                            </div>
                            <p className="text-white/70 text-xs line-clamp-2">{problem.description}</p>
                          </div>
                        ))
                      )}
                      
                      {/* Pagination */}
                      <div className="flex justify-between items-center pt-4">
                        <Button
                          onClick={() => setProblemsPage(Math.max(0, problemsPage - 1))}
                          disabled={problemsPage === 0}
                          variant="outline"
                          size="sm"
                          className="border-white/30 text-white hover:bg-white/10"
                        >
                          <ChevronLeft className="w-4 h-4" />
                        </Button>
                        <span className="text-white/70 text-sm">
                          {problemsPage * 20 + 1}-{Math.min((problemsPage + 1) * 20, selectedCompany.total_problems)}
                        </span>
                        <Button
                          onClick={() => setProblemsPage(problemsPage + 1)}
                          disabled={(problemsPage + 1) * 20 >= selectedCompany.total_problems}
                          variant="outline"
                          size="sm"
                          className="border-white/30 text-white hover:bg-white/10"
                        >
                          <ChevronRight className="w-4 h-4" />
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                </div>

                {/* Editor */}
                <div className="lg:col-span-2 space-y-4">
                  {selectedProblem ? (
                    <>
                      {/* Problem Description */}
                      <Card className="glass-effect border-white/20" data-testid="problem-description">
                        <CardHeader>
                          <div className="flex items-center justify-between">
                            <div>
                              <CardTitle className="text-white flex items-center gap-2">
                                <CodeIcon className="w-5 h-5" />
                                {selectedProblem.title}
                              </CardTitle>
                              <CardDescription className={`${getDifficultyColor(selectedProblem.difficulty)}`}>
                                {selectedProblem.difficulty.charAt(0).toUpperCase() + selectedProblem.difficulty.slice(1)}
                              </CardDescription>
                            </div>
                            <div className="flex gap-2">
                              <select
                                value={language}
                                onChange={(e) => setLanguage(e.target.value)}
                                className="px-3 py-2 rounded-md bg-white/10 border border-white/20 text-white text-sm"
                                data-testid="language-select"
                              >
                                <option value="python">Python</option>
                                <option value="javascript">JavaScript</option>
                                <option value="java">Java</option>
                              </select>
                            </div>
                          </div>
                        </CardHeader>
                        <CardContent>
                          <p className="text-white/90 mb-4">{selectedProblem.description}</p>
                          
                          {selectedProblem.examples && selectedProblem.examples.length > 0 && (
                            <div className="mb-4">
                              <h4 className="text-white font-semibold mb-2">Examples:</h4>
                              {selectedProblem.examples.map((example, idx) => (
                                <div key={idx} className="bg-white/5 p-3 rounded mb-2">
                                  <p className="text-white/70 text-sm">
                                    <span className="font-semibold">Input:</span> {example.input}
                                  </p>
                                  <p className="text-white/70 text-sm">
                                    <span className="font-semibold">Output:</span> {example.output}
                                  </p>
                                </div>
                              ))}
                            </div>
                          )}
                          
                          {selectedProblem.constraints && selectedProblem.constraints.length > 0 && (
                            <div>
                              <h4 className="text-white font-semibold mb-2">Constraints:</h4>
                              <ul className="list-disc list-inside text-white/70 text-sm space-y-1">
                                {selectedProblem.constraints.map((constraint, idx) => (
                                  <li key={idx}>{constraint}</li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </CardContent>
                      </Card>

                      {/* Code Editor */}
                      <Card className="glass-effect border-white/20" data-testid="code-editor-card">
                        <CardContent className="p-0">
                          <div className="h-[400px] rounded-lg overflow-hidden">
                            <Editor
                              height="100%"
                              defaultLanguage={language}
                              language={language}
                              theme="vs-dark"
                              value={code}
                              onChange={(value) => setCode(value || '')}
                              options={{
                                minimap: { enabled: false },
                                fontSize: 14,
                                lineNumbers: 'on',
                                roundedSelection: true,
                                scrollBeyondLastLine: false,
                                automaticLayout: true
                              }}
                            />
                          </div>
                        </CardContent>
                      </Card>

                      {/* Submit Button */}
                      <div className="flex justify-end gap-3">
                        <Button
                          onClick={submitCode}
                          disabled={submitting}
                          className="bg-white hover:bg-white/90 text-purple-600 font-semibold"
                          data-testid="submit-code-button"
                        >
                          <Play className="w-4 h-4 mr-2" />
                          {submitting ? 'Running...' : 'Run Code'}
                        </Button>
                      </div>

                      {/* Results */}
                      {result && (
                        <Card className="glass-effect border-white/20 animate-fade-in" data-testid="code-results">
                          <CardHeader>
                            <CardTitle className="text-white flex items-center gap-2">
                              <CheckCircle className="w-5 h-5 text-green-400" />
                              Results
                            </CardTitle>
                          </CardHeader>
                          <CardContent>
                            <div className="grid grid-cols-3 gap-4">
                              <div className="bg-white/5 p-4 rounded-lg text-center">
                                <p className="text-white/70 text-sm mb-1">Test Cases Passed</p>
                                <p className="text-3xl font-bold text-white">
                                  {result.test_cases_passed}/{result.total_test_cases}
                                </p>
                              </div>
                              <div className="bg-white/5 p-4 rounded-lg text-center">
                                <p className="text-white/70 text-sm mb-1">Accuracy</p>
                                <p className="text-3xl font-bold text-green-400">{result.accuracy.toFixed(1)}%</p>
                              </div>
                              <div className="bg-white/5 p-4 rounded-lg text-center">
                                <p className="text-white/70 text-sm mb-1">Status</p>
                                <p className="text-xl font-bold text-white">
                                  {result.test_cases_passed === result.total_test_cases ? '✅ Passed' : '❌ Failed'}
                                </p>
                              </div>
                            </div>
                          </CardContent>
                        </Card>
                      )}
                    </>
                  ) : (
                    <Card className="glass-effect border-white/20 h-[600px] flex items-center justify-center">
                      <CardContent className="text-center">
                        <CodeIcon className="w-16 h-16 text-white/50 mx-auto mb-4" />
                        <p className="text-white/70 text-lg">Select a problem to start coding</p>
                      </CardContent>
                    </Card>
                  )}
                </div>
              </div>
            )}

            {/* MCQs Tab */}
            {activeTab === 'mcqs' && (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                {/* MCQ List */}
                <div className="lg:col-span-1">
                  <Card className="glass-effect border-white/20" data-testid="mcqs-list">
                    <CardHeader>
                      <CardTitle className="text-white">MCQ Questions</CardTitle>
                      <CardDescription className="text-white/70">
                        Page {mcqsPage + 1} of {Math.ceil(selectedCompany.total_mcqs / 20)}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      {loading ? (
                        <p className="text-white/70 text-center py-4">Loading...</p>
                      ) : (
                        mcqs.map((mcq, idx) => (
                          <div
                            key={mcq.id}
                            className={`p-4 rounded-lg cursor-pointer transition-colors ${
                              selectedMCQ?.id === mcq.id
                                ? 'bg-white/20'
                                : 'bg-white/5 hover:bg-white/10'
                            }`}
                            onClick={() => selectMCQ(mcq)}
                            data-testid={`mcq-${mcq.id}`}
                          >
                            <div className="flex items-center justify-between mb-2">
                              <h3 className="text-white font-semibold text-sm">Question {mcqsPage * 20 + idx + 1}</h3>
                              <span className={`text-xs font-bold ${getDifficultyColor(mcq.difficulty)}`}>
                                {mcq.difficulty.toUpperCase()}
                              </span>
                            </div>
                            <p className="text-white/70 text-xs">{mcq.topic}</p>
                          </div>
                        ))
                      )}
                      
                      {/* Pagination */}
                      <div className="flex justify-between items-center pt-4">
                        <Button
                          onClick={() => setMcqsPage(Math.max(0, mcqsPage - 1))}
                          disabled={mcqsPage === 0}
                          variant="outline"
                          size="sm"
                          className="border-white/30 text-white hover:bg-white/10"
                        >
                          <ChevronLeft className="w-4 h-4" />
                        </Button>
                        <span className="text-white/70 text-sm">
                          {mcqsPage * 20 + 1}-{Math.min((mcqsPage + 1) * 20, selectedCompany.total_mcqs)}
                        </span>
                        <Button
                          onClick={() => setMcqsPage(mcqsPage + 1)}
                          disabled={(mcqsPage + 1) * 20 >= selectedCompany.total_mcqs}
                          variant="outline"
                          size="sm"
                          className="border-white/30 text-white hover:bg-white/10"
                        >
                          <ChevronRight className="w-4 h-4" />
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                </div>

                {/* MCQ Question Display */}
                <div className="lg:col-span-2">
                  {selectedMCQ ? (
                    <div className="space-y-4">
                      <Card className="glass-effect border-white/20" data-testid="mcq-question">
                        <CardHeader>
                          <CardTitle className="text-white flex items-center gap-2">
                            <BookOpen className="w-5 h-5" />
                            {selectedMCQ.question}
                          </CardTitle>
                          <CardDescription className="text-white/70">
                            Topic: {selectedMCQ.topic} • {selectedMCQ.difficulty}
                          </CardDescription>
                        </CardHeader>
                        <CardContent className="space-y-4">
                          {/* Options */}
                          <div className="space-y-3">
                            {selectedMCQ.options.map((option, idx) => (
                              <div
                                key={idx}
                                onClick={() => !mcqResult && setSelectedAnswer(idx)}
                                className={`p-4 rounded-lg cursor-pointer transition-all border-2 ${
                                  selectedAnswer === idx
                                    ? 'bg-white/20 border-white/50'
                                    : 'bg-white/5 border-white/20 hover:bg-white/10'
                                } ${mcqResult && idx === selectedMCQ.correct_answer ? 'border-green-400 bg-green-400/10' : ''}
                                ${mcqResult && selectedAnswer === idx && idx !== selectedMCQ.correct_answer ? 'border-red-400 bg-red-400/10' : ''}`}
                                data-testid={`mcq-option-${idx}`}
                              >
                                <div className="flex items-center gap-3">
                                  <div className={`w-8 h-8 rounded-full flex items-center justify-center border-2 ${
                                    selectedAnswer === idx ? 'bg-white text-purple-600 border-white' : 'border-white/50 text-white/70'
                                  }`}>
                                    {String.fromCharCode(65 + idx)}
                                  </div>
                                  <p className="text-white">{option}</p>
                                </div>
                              </div>
                            ))}
                          </div>

                          {/* Submit Button */}
                          {!mcqResult && (
                            <div className="flex justify-end">
                              <Button
                                onClick={submitMCQAnswer}
                                disabled={selectedAnswer === null || submitting}
                                className="bg-white hover:bg-white/90 text-purple-600 font-semibold"
                                data-testid="submit-mcq-button"
                              >
                                <CheckCircle className="w-4 h-4 mr-2" />
                                {submitting ? 'Submitting...' : 'Submit Answer'}
                              </Button>
                            </div>
                          )}

                          {/* Result */}
                          {mcqResult && (
                            <Card className={`border-2 ${mcqResult.correct ? 'border-green-400 bg-green-400/10' : 'border-red-400 bg-red-400/10'} animate-fade-in`} data-testid="mcq-result">
                              <CardHeader>
                                <CardTitle className={`${mcqResult.correct ? 'text-green-400' : 'text-red-400'} flex items-center gap-2`}>
                                  {mcqResult.correct ? '✅ Correct!' : '❌ Incorrect'}
                                </CardTitle>
                              </CardHeader>
                              <CardContent>
                                <p className="text-white mb-3">
                                  <span className="font-semibold">Correct Answer:</span> {selectedMCQ.options[selectedMCQ.correct_answer]}
                                </p>
                                <p className="text-white/90">
                                  <span className="font-semibold">Explanation:</span> {selectedMCQ.explanation}
                                </p>
                                <div className="mt-4">
                                  <Button
                                    onClick={() => {
                                      setSelectedMCQ(null);
                                      setMcqResult(null);
                                      setSelectedAnswer(null);
                                    }}
                                    className="bg-white/20 hover:bg-white/30 text-white"
                                  >
                                    Next Question
                                  </Button>
                                </div>
                              </CardContent>
                            </Card>
                          )}
                        </CardContent>
                      </Card>
                    </div>
                  ) : (
                    <Card className="glass-effect border-white/20 h-[600px] flex items-center justify-center">
                      <CardContent className="text-center">
                        <BookOpen className="w-16 h-16 text-white/50 mx-auto mb-4" />
                        <p className="text-white/70 text-lg">Select an MCQ to start</p>
                      </CardContent>
                    </Card>
                  )}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default CodingPractice;
