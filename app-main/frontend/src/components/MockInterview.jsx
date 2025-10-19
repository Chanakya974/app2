import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './ui/card';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Label } from './ui/label';
import { toast } from 'sonner';
import { ArrowLeft, Mic, MicOff, Send, User, Bot } from 'lucide-react';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from './ui/select';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const MockInterview = ({ user }) => {
  const navigate = useNavigate();
  const [session, setSession] = useState(null);
  const [messages, setMessages] = useState([]);
  const [inputMessage, setInputMessage] = useState('');
  const [sending, setSending] = useState(false);
  const [listening, setListening] = useState(false);
  const [interviewType, setInterviewType] = useState('hr');
  const [jobRole, setJobRole] = useState('');
  const [enableVideo, setEnableVideo] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [videoStream, setVideoStream] = useState(null);
  const messagesEndRef = useRef(null);
  const recognitionRef = useRef(null);
  const videoRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const recordedChunksRef = useRef([]);

  useEffect(() => {
    // Initialize speech recognition
    if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
      const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
      recognitionRef.current = new SpeechRecognition();
      recognitionRef.current.continuous = false;
      recognitionRef.current.interimResults = false;

      recognitionRef.current.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        setInputMessage(transcript);
        setListening(false);
      };

      recognitionRef.current.onerror = () => {
        setListening(false);
        toast.error('Speech recognition error');
      };

      recognitionRef.current.onend = () => {
        setListening(false);
      };
    }
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const startInterview = async () => {
    try {
      // Start video if enabled
      if (enableVideo) {
        await startVideoRecording();
      }

      const response = await axios.post(`${API}/interview/start`, {
        user_id: user.id,
        interview_type: interviewType,
        job_role: jobRole || null,
        enable_video: enableVideo
      });
      setSession(response.data);
      setMessages(response.data.messages);
      toast.success('Interview started!');
      
      // Speak the first question
      speakText(response.data.messages[0].content);
    } catch (error) {
      toast.error('Failed to start interview');
    }
  };

  const startVideoRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ 
        video: true, 
        audio: true 
      });
      
      setVideoStream(stream);
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }

      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      recordedChunksRef.current = [];

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          recordedChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.start();
      setIsRecording(true);
      toast.success('Video recording started');
    } catch (error) {
      toast.error('Failed to access camera: ' + error.message);
      setEnableVideo(false);
    }
  };

  const stopVideoRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }

    if (videoStream) {
      videoStream.getTracks().forEach(track => track.stop());
      setVideoStream(null);
    }

    // Download recorded video
    if (recordedChunksRef.current.length > 0) {
      const blob = new Blob(recordedChunksRef.current, { type: 'video/webm' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `interview-${session?.id || 'recording'}.webm`;
      a.click();
      toast.success('Interview video saved');
    }
  };

  const sendMessage = async () => {
    if (!inputMessage.trim() || !session) return;

    const userMessage = {
      role: 'candidate',
      content: inputMessage,
      timestamp: new Date().toISOString()
    };

    setMessages([...messages, userMessage]);
    setInputMessage('');
    setSending(true);

    try {
      const response = await axios.post(`${API}/interview/message`, {
        session_id: session.id,
        message: inputMessage,
        is_user: true
      });

      const aiMessage = {
        role: 'interviewer',
        content: response.data.response,
        timestamp: new Date().toISOString()
      };

      setMessages((prev) => [...prev, aiMessage]);
      speakText(response.data.response);
    } catch (error) {
      toast.error('Failed to send message');
    }
    setSending(false);
  };

  const completeInterview = async () => {
    if (!session) return;

    // Stop video recording if enabled
    if (enableVideo) {
      stopVideoRecording();
    }

    try {
      const response = await axios.post(`${API}/interview/${session.id}/complete`);
      toast.success('Interview completed!');
      
      // Show results
      setTimeout(() => {
        alert(
          `Interview Summary:\n` +
          `Confidence Score: ${response.data.confidence_score}/100\n` +
          `Communication Score: ${response.data.communication_score}/100\n\n` +
          `${response.data.summary}`
        );
        navigate('/analytics');
      }, 500);
    } catch (error) {
      toast.error('Failed to complete interview');
    }
  };

  const toggleListening = () => {
    if (!recognitionRef.current) {
      toast.error('Speech recognition not supported');
      return;
    }

    if (listening) {
      recognitionRef.current.stop();
      setListening(false);
    } else {
      recognitionRef.current.start();
      setListening(true);
    }
  };

  const speakText = (text) => {
    if ('speechSynthesis' in window) {
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.rate = 0.9;
      utterance.pitch = 1;
      window.speechSynthesis.speak(utterance);
    }
  };

  return (
    <div className="min-h-screen p-6" data-testid="mock-interview-page">
      <div className="max-w-4xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-8 animate-fade-in">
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
              <h1 className="text-4xl font-bold text-white">Mock Interview</h1>
              <p className="text-white/70">Practice with AI interviewer</p>
            </div>
          </div>
        </div>

        {!session ? (
          /* Setup Screen */
          <Card className="glass-effect border-white/20 animate-slide-in" data-testid="interview-setup">
            <CardHeader>
              <CardTitle className="text-white">Start Interview</CardTitle>
              <CardDescription className="text-white/70">
                Choose your interview type and job role
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label className="text-white">Interview Type</Label>
                <Select value={interviewType} onValueChange={setInterviewType}>
                  <SelectTrigger className="bg-white/10 border-white/20 text-white" data-testid="interview-type-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="hr">HR Interview</SelectItem>
                    <SelectItem value="technical">Technical Interview</SelectItem>
                    <SelectItem value="behavioral">Behavioral Interview</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label className="text-white">Job Role (Optional)</Label>
                <Input
                  placeholder="e.g., Software Engineer, Data Analyst"
                  className="bg-white/10 border-white/20 text-white placeholder:text-white/50"
                  value={jobRole}
                  onChange={(e) => setJobRole(e.target.value)}
                  data-testid="job-role-input"
                />
              </div>
              <div className="flex items-center space-x-2 bg-white/5 p-4 rounded-lg">
                <input
                  type="checkbox"
                  id="enable-video"
                  checked={enableVideo}
                  onChange={(e) => setEnableVideo(e.target.checked)}
                  className="w-5 h-5 rounded"
                  data-testid="enable-video-checkbox"
                />
                <Label htmlFor="enable-video" className="text-white cursor-pointer">
                  Enable Video Recording (Camera will be used to record your interview)
                </Label>
              </div>
              <Button
                onClick={startInterview}
                className="w-full bg-white hover:bg-white/90 text-purple-600 font-semibold"
                data-testid="start-interview-button"
              >
                Start Interview
              </Button>
            </CardContent>
          </Card>
        ) : (
          /* Interview Screen */
          <div className="space-y-4 animate-fade-in">
            {/* Video Preview */}
            {enableVideo && isRecording && (
              <Card className="glass-effect border-white/20" data-testid="video-preview">
                <CardContent className="p-4">
                  <div className="relative">
                    <video
                      ref={videoRef}
                      autoPlay
                      muted
                      className="w-full h-48 bg-black rounded-lg object-cover"
                    />
                    <div className="absolute top-2 right-2 bg-red-500 text-white px-3 py-1 rounded-full text-sm flex items-center gap-2">
                      <div className="w-2 h-2 bg-white rounded-full animate-pulse"></div>
                      Recording
                    </div>
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Messages */}
            <Card className="glass-effect border-white/20 h-[500px] flex flex-col" data-testid="interview-chat">
              <CardHeader className="border-b border-white/20">
                <CardTitle className="text-white">Interview in Progress</CardTitle>
                <CardDescription className="text-white/70">
                  {interviewType.charAt(0).toUpperCase() + interviewType.slice(1)} Interview
                  {jobRole && ` - ${jobRole}`}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex-1 overflow-y-auto p-4 space-y-4">
                {messages.map((msg, idx) => (
                  <div
                    key={idx}
                    className={`flex gap-3 ${msg.role === 'candidate' ? 'justify-end' : 'justify-start'}`}
                  >
                    {msg.role === 'interviewer' && (
                      <div className="w-8 h-8 rounded-full bg-purple-500 flex items-center justify-center flex-shrink-0">
                        <Bot className="w-5 h-5 text-white" />
                      </div>
                    )}
                    <div
                      className={`max-w-[70%] p-3 rounded-lg ${
                        msg.role === 'candidate'
                          ? 'bg-white text-purple-900'
                          : 'bg-white/10 text-white'
                      }`}
                    >
                      <p className="text-sm">{msg.content}</p>
                    </div>
                    {msg.role === 'candidate' && (
                      <div className="w-8 h-8 rounded-full bg-white flex items-center justify-center flex-shrink-0">
                        <User className="w-5 h-5 text-purple-600" />
                      </div>
                    )}
                  </div>
                ))}
                <div ref={messagesEndRef} />
              </CardContent>
            </Card>

            {/* Input */}
            <Card className="glass-effect border-white/20" data-testid="message-input-section">
              <CardContent className="p-4">
                <div className="flex gap-2">
                  <Input
                    placeholder="Type your answer or use voice input..."
                    className="flex-1 bg-white/10 border-white/20 text-white placeholder:text-white/50"
                    value={inputMessage}
                    onChange={(e) => setInputMessage(e.target.value)}
                    onKeyPress={(e) => e.key === 'Enter' && sendMessage()}
                    disabled={sending}
                    data-testid="message-input"
                  />
                  <Button
                    onClick={toggleListening}
                    variant="outline"
                    className={`border-white/30 ${listening ? 'bg-red-500 text-white' : 'text-white'} hover:bg-white/10`}
                    data-testid="voice-input-button"
                  >
                    {listening ? <MicOff className="w-5 h-5" /> : <Mic className="w-5 h-5" />}
                  </Button>
                  <Button
                    onClick={sendMessage}
                    disabled={sending || !inputMessage.trim()}
                    className="bg-white hover:bg-white/90 text-purple-600"
                    data-testid="send-message-button"
                  >
                    <Send className="w-5 h-5" />
                  </Button>
                </div>
                <div className="mt-3 flex justify-end">
                  <Button
                    onClick={completeInterview}
                    variant="outline"
                    className="border-white/30 text-white hover:bg-white/10"
                    data-testid="complete-interview-button"
                  >
                    Complete Interview
                  </Button>
                </div>
              </CardContent>
            </Card>
          </div>
        )}
      </div>
    </div>
  );
};

export default MockInterview;
