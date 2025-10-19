import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './ui/card';
import { Button } from './ui/button';
import { ArrowLeft, TrendingUp, FileText, MessageSquare, Code } from 'lucide-react';
import { Line } from 'react-chartjs-2';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler
} from 'chart.js';

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler
);

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const Analytics = ({ user }) => {
  const navigate = useNavigate();
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchAnalytics();
  }, []);

  const fetchAnalytics = async () => {
    try {
      const response = await axios.get(`${API}/analytics/my-progress`);
      setAnalytics(response.data);
    } catch (error) {
      console.error('Failed to fetch analytics', error);
    }
    setLoading(false);
  };

  const chartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        display: true,
        labels: {
          color: 'rgba(255, 255, 255, 0.8)'
        }
      }
    },
    scales: {
      y: {
        beginAtZero: true,
        max: 100,
        ticks: {
          color: 'rgba(255, 255, 255, 0.7)'
        },
        grid: {
          color: 'rgba(255, 255, 255, 0.1)'
        }
      },
      x: {
        ticks: {
          color: 'rgba(255, 255, 255, 0.7)'
        },
        grid: {
          color: 'rgba(255, 255, 255, 0.1)'
        }
      }
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-white"></div>
      </div>
    );
  }

  const resumeData = {
    labels: analytics?.resume_scores?.map((_, i) => `Review ${i + 1}`) || [],
    datasets: [
      {
        label: 'Resume Score',
        data: analytics?.resume_scores || [],
        borderColor: 'rgb(59, 130, 246)',
        backgroundColor: 'rgba(59, 130, 246, 0.2)',
        fill: true,
        tension: 0.4
      }
    ]
  };

  const interviewData = {
    labels: analytics?.interview_confidence?.map((_, i) => `Interview ${i + 1}`) || [],
    datasets: [
      {
        label: 'Confidence',
        data: analytics?.interview_confidence || [],
        borderColor: 'rgb(168, 85, 247)',
        backgroundColor: 'rgba(168, 85, 247, 0.2)',
        fill: true,
        tension: 0.4
      },
      {
        label: 'Communication',
        data: analytics?.interview_communication || [],
        borderColor: 'rgb(236, 72, 153)',
        backgroundColor: 'rgba(236, 72, 153, 0.2)',
        fill: true,
        tension: 0.4
      }
    ]
  };

  const codingData = {
    labels: analytics?.coding_accuracy?.map((_, i) => `Problem ${i + 1}`) || [],
    datasets: [
      {
        label: 'Coding Accuracy',
        data: analytics?.coding_accuracy || [],
        borderColor: 'rgb(34, 197, 94)',
        backgroundColor: 'rgba(34, 197, 94, 0.2)',
        fill: true,
        tension: 0.4
      }
    ]
  };

  return (
    <div className="min-h-screen p-6" data-testid="analytics-page">
      <div className="max-w-7xl mx-auto">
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
              <h1 className="text-4xl font-bold text-white">Analytics Dashboard</h1>
              <p className="text-white/70">Track your progress and performance</p>
            </div>
          </div>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8 animate-slide-in">
          <Card className="glass-effect border-white/20" data-testid="total-resumes-card">
            <CardContent className="pt-6">
              <div className="flex items-center gap-4">
                <div className="p-3 rounded-lg bg-blue-500/20">
                  <FileText className="w-8 h-8 text-blue-400" />
                </div>
                <div>
                  <p className="text-white/70 text-sm">Resume Reviews</p>
                  <p className="text-3xl font-bold text-white">{analytics?.total_resumes || 0}</p>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="glass-effect border-white/20" data-testid="total-interviews-card">
            <CardContent className="pt-6">
              <div className="flex items-center gap-4">
                <div className="p-3 rounded-lg bg-purple-500/20">
                  <MessageSquare className="w-8 h-8 text-purple-400" />
                </div>
                <div>
                  <p className="text-white/70 text-sm">Mock Interviews</p>
                  <p className="text-3xl font-bold text-white">{analytics?.total_interviews || 0}</p>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="glass-effect border-white/20" data-testid="total-coding-card">
            <CardContent className="pt-6">
              <div className="flex items-center gap-4">
                <div className="p-3 rounded-lg bg-green-500/20">
                  <Code className="w-8 h-8 text-green-400" />
                </div>
                <div>
                  <p className="text-white/70 text-sm">Coding Sessions</p>
                  <p className="text-3xl font-bold text-white">{analytics?.total_coding_sessions || 0}</p>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Charts */}
        <div className="space-y-6">
          {/* Resume Score Trend */}
          {analytics?.resume_scores?.length > 0 && (
            <Card className="glass-effect border-white/20 animate-fade-in" data-testid="resume-chart">
              <CardHeader>
                <CardTitle className="text-white flex items-center gap-2">
                  <TrendingUp className="w-5 h-5" />
                  Resume Score Trend
                </CardTitle>
                <CardDescription className="text-white/70">Track your resume improvement over time</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-[300px]">
                  <Line data={resumeData} options={chartOptions} />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Interview Performance */}
          {analytics?.interview_confidence?.length > 0 && (
            <Card className="glass-effect border-white/20 animate-fade-in" data-testid="interview-chart">
              <CardHeader>
                <CardTitle className="text-white flex items-center gap-2">
                  <MessageSquare className="w-5 h-5" />
                  Interview Performance
                </CardTitle>
                <CardDescription className="text-white/70">Confidence and communication scores</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-[300px]">
                  <Line data={interviewData} options={chartOptions} />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Coding Accuracy */}
          {analytics?.coding_accuracy?.length > 0 && (
            <Card className="glass-effect border-white/20 animate-fade-in" data-testid="coding-chart">
              <CardHeader>
                <CardTitle className="text-white flex items-center gap-2">
                  <Code className="w-5 h-5" />
                  Coding Accuracy
                </CardTitle>
                <CardDescription className="text-white/70">Problem-solving accuracy over time</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-[300px]">
                  <Line data={codingData} options={chartOptions} />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Empty State */}
          {!analytics?.resume_scores?.length &&
            !analytics?.interview_confidence?.length &&
            !analytics?.coding_accuracy?.length && (
              <Card className="glass-effect border-white/20 h-[400px] flex items-center justify-center">
                <CardContent className="text-center">
                  <TrendingUp className="w-16 h-16 text-white/50 mx-auto mb-4" />
                  <p className="text-white/70 text-lg mb-2">No data available yet</p>
                  <p className="text-white/50 text-sm">Start using the platform to see your progress here</p>
                </CardContent>
              </Card>
            )}
        </div>
      </div>
    </div>
  );
};

export default Analytics;
