import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import DashboardPage from './pages/DashboardPage';
import DocumentComparisonPage from './pages/DocumentComparisonPage';
import ComparisonHistoryPage from './pages/ComparisonHistoryPage';
import SchemaManagementPage from './pages/SchemaManagementPage';
import ManualReviewPage from './pages/ManualReviewPage';
import AnalyticsPage from './pages/AnalyticsPage';
import AuditHistoryPage from './pages/AuditHistoryPage';

export default function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/compare" element={<DocumentComparisonPage />} />
          <Route path="/history" element={<ComparisonHistoryPage />} />
          <Route path="/schemas" element={<SchemaManagementPage />} />
          <Route path="/review" element={<ManualReviewPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/audit" element={<AuditHistoryPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}
