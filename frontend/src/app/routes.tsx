import type { RouteObject } from "react-router";

import { SiteLayout } from "../components/SiteLayout";
import { RequireAuth, SignedOutOnly } from "../features/auth/guards";
import { ErrorPage } from "../pages/ErrorPage";
import { HomePage } from "../pages/HomePage";
import { LoginPage } from "../pages/LoginPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { SignUpPage } from "../pages/SignUpPage";
import { WorkspaceHomePage } from "../pages/WorkspaceHomePage";

export const routes: RouteObject[] = [
  {
    element: <SiteLayout />,
    errorElement: <ErrorPage />,
    children: [
      { index: true, element: <HomePage /> },
      {
        element: <SignedOutOnly />,
        children: [
          { path: "login", element: <LoginPage /> },
          { path: "signup", element: <SignUpPage /> },
        ],
      },
      {
        path: "app",
        element: <RequireAuth />,
        children: [{ index: true, element: <WorkspaceHomePage /> }],
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
