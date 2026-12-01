import type { RouteObject } from 'react-router'
import { RepositoryOverview } from '../features/repositories/RepositoryOverview'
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
          { path: 'repositories/:repositoryId', element: <RepositoryOverview /> },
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
