import type { ComponentType } from 'react'
import { createBrowserRouter } from 'react-router'

import { Loading } from '@/components/Loading'
import { AppShell } from './AppShell'
import { RouteError } from './RouteError'

type PageModule = { default: ComponentType }

/** Route-level code splitting keeps the initial bundle small (performance budget PB-15). */
const page = (load: () => Promise<PageModule>) => async () => ({
  Component: (await load()).default,
})

export const router = createBrowserRouter([
  {
    Component: AppShell,
    // While the code of the first page loads.
    HydrateFallback: () => (
      <div className="flex min-h-dvh items-center justify-center">
        <Loading label="Loading…" />
      </div>
    ),
    children: [
      {
        // Inside the shell, so that the navigation survives a broken page.
        ErrorBoundary: RouteError,
        children: [
          { index: true, lazy: page(() => import('@/features/dashboard/DashboardPage')) },
          { path: 'topology', lazy: page(() => import('@/features/topology/TopologyPage')) },
          { path: 'telemetry', lazy: page(() => import('@/features/telemetry/TelemetryPage')) },
          { path: 'scenarios', lazy: page(() => import('@/features/scenarios/ScenariosPage')) },
          { path: 'simulations', lazy: page(() => import('@/features/simulations/SimulationsPage')) },
          { path: 'simulations/new', lazy: page(() => import('@/features/simulations/NewSimulationPage')) },
          {
            path: 'simulations/:runId',
            lazy: page(() => import('@/features/simulations/SimulationDetailPage')),
          },
          { path: 'incidents', lazy: page(() => import('@/features/incidents/IncidentsPage')) },
          {
            path: 'incidents/:incidentId',
            lazy: page(() => import('@/features/incidents/IncidentDetailPage')),
          },
          { path: 'benchmarks', lazy: page(() => import('@/features/benchmarks/BenchmarksPage')) },
          {
            path: 'benchmarks/:benchmarkId',
            lazy: page(() => import('@/features/benchmarks/BenchmarkDetailPage')),
          },
          { path: 'about', lazy: page(() => import('@/features/about/AboutPage')) },
          { path: '*', lazy: page(() => import('./NotFoundPage')) },
        ],
      },
    ],
  },
])
