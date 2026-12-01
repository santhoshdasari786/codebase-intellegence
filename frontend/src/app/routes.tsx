import type { RouteObject } from 'react-router'
import { Layout } from './Layout'
import { NotBuiltPage } from './pages/NotBuiltPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { RepositoriesPage } from './pages/RepositoriesPage'
import { RouteErrorPage } from './pages/RouteErrorPage'

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      {
        errorElement: <RouteErrorPage />,
        children: [
          { index: true, element: <RepositoriesPage /> },
          { path: 'repositories/:repositoryId', element: <NotBuiltPage title="Overview" /> },
          {
            path: 'repositories/:repositoryId/chat/:conversationId?',
            element: <NotBuiltPage title="Chat" />,
          },
          { path: 'repositories/:repositoryId/files/*', element: <NotBuiltPage title="Files" /> },
          {
            path: 'repositories/:repositoryId/endpoints',
            element: <NotBuiltPage title="Endpoints" />,
          },
          {
            path: 'repositories/:repositoryId/dependencies',
            element: <NotBuiltPage title="Dependencies" />,
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]
