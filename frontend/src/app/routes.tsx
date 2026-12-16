import type { RouteObject } from "react-router";

import { AppLayout } from "../components/AppLayout";
import { SiteLayout } from "../components/SiteLayout";
import { RequireAuth, SignedOutOnly } from "../features/auth/guards";
import { ActivityPage } from "../pages/ActivityPage";
import { ApprovalsPage, NoProposalOpen } from "../pages/ApprovalsPage";
import { EnquiriesPage } from "../pages/EnquiriesPage";
import { EnquiryPage } from "../pages/EnquiryPage";
import { ErrorPage } from "../pages/ErrorPage";
import { HistoryPage } from "../pages/HistoryPage";
import { HomePage } from "../pages/HomePage";
import { JoinPage } from "../pages/JoinPage";
import { LeadPage } from "../pages/LeadPage";
import { LeadsPage } from "../pages/LeadsPage";
import { LoginPage } from "../pages/LoginPage";
import { NewEnquiryPage } from "../pages/NewEnquiryPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { OverviewPage } from "../pages/OverviewPage";
import { ProposalPage } from "../pages/ProposalPage";
import { RunPage } from "../pages/RunPage";
import { SettingsPage } from "../pages/SettingsPage";
import { SignUpPage } from "../pages/SignUpPage";

export const routes: RouteObject[] = [
  {
    path: "app",
    element: <RequireAuth />,
    errorElement: <ErrorPage />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <OverviewPage /> },
          {
            path: "approvals",
            element: <ApprovalsPage />,
            children: [
              { index: true, element: <NoProposalOpen /> },
              { path: ":proposalId", element: <ProposalPage /> },
            ],
          },
          { path: "enquiries", element: <EnquiriesPage /> },
          { path: "enquiries/new", element: <NewEnquiryPage /> },
          { path: "enquiries/:enquiryId", element: <EnquiryPage /> },
          { path: "leads", element: <LeadsPage /> },
          { path: "leads/:leadId", element: <LeadPage /> },
          { path: "activity", element: <ActivityPage /> },
          { path: "history", element: <HistoryPage /> },
          { path: "history/:runId", element: <RunPage /> },
          { path: "settings", element: <SettingsPage /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
  {
    element: <SiteLayout />,
    errorElement: <ErrorPage />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "join", element: <JoinPage /> },
      {
        element: <SignedOutOnly />,
        children: [
          { path: "login", element: <LoginPage /> },
          { path: "signup", element: <SignUpPage /> },
        ],
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
