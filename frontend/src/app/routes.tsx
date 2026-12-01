import type { RouteObject } from 'react-router'
import { Chat } from '../features/chat/Chat'
import { Dependencies } from '../features/dependencies/Dependencies'
import { Endpoints } from '../features/endpoints/Endpoints'
import { Explorer } from '../features/explorer/Explorer'
import { RepositoryOverview } from '../features/repositories/RepositoryOverview'
import { RepositoryShell } from '../features/repositories/RepositoryShell'
import { Layout } from './Layout'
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
            path: 'repositories/:repositoryId',
            element: <RepositoryShell />,
            children: [
              { path: 'chat/:conversationId?', element: <Chat /> },
              { path: 'files/*', element: <Explorer /> },
              { path: 'endpoints', element: <Endpoints /> },
              { path: 'dependencies', element: <Dependencies /> },
            ],
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]
