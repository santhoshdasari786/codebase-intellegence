"""A made-up Express service in TypeScript and JavaScript."""

FILES: dict[str, str] = {
    "package.json": """{
  "name": "shop",
  "dependencies": {
    "express": "^4.19.0",
    "@scope/logger": "1.0.0"
  },
  "devDependencies": {
    "typescript": "~5.9.0"
  },
  "peerDependencies": { "react": ">=18" },
  "optionalDependencies": {
    "fsevents": "*"
  },
  "scripts": { "dependencies": "not a package" }
}
""",
    "src/server.ts": """import express from 'express'
import path from 'node:path'
import fs from 'fs'
import { log } from '@scope/logger/format'
import usersRouter from './routes/users'
import { orders as orderRoutes } from './routes/orders.js'
import missing from './nowhere'
import aliased from '@/config'

const app = express()
const legacy = require('./legacy')
const base = process.env.BASE

app.use(express.json())
app.use('/api/users', usersRouter)
app.use('/api/orders', orderRoutes)
app.use('/old', legacy)
app.use(base, usersRouter)

app.get('/health', (req, res) => res.send('ok'))
app.get('title')

export default app
""",
    "src/routes/users.ts": """import { Router } from 'express'
import * as controller from '../controllers/users'

const router = Router()

router.get('/', controller.list)
router.post('/', auth, controller.create)
router
  .route('/:id')
  .get(controller.read)
  .delete(function removeUser(req, res) {})

export default router
""",
    "src/routes/orders.ts": """import express from 'express'

export const orders = express.Router()

orders.get(['/open', '/closed'], listOrders)
orders.all('/audit', audit)
orders.get(`/by/${kind}`, listOrders)
""",
    "src/controllers/users.ts": "export const list = () => []\n",
    "src/legacy.js": """const express = require('express')
const router = express.Router()

router.put('/thing', async function (req, res) {})

module.exports = router
""",
}

ENDPOINTS: set[tuple[str, str, str, str, bool]] = {
    ("GET", "/health", "", "src/server.ts", True),
    ("GET", "/api/users", "controller.list", "src/routes/users.ts", True),
    ("POST", "/api/users", "controller.create", "src/routes/users.ts", True),
    ("GET", "/api/users/:id", "controller.read", "src/routes/users.ts", True),
    ("DELETE", "/api/users/:id", "removeUser", "src/routes/users.ts", True),
    ("GET", "{?}", "controller.list", "src/routes/users.ts", False),
    ("POST", "{?}", "controller.create", "src/routes/users.ts", False),
    ("GET", "{?}/:id", "controller.read", "src/routes/users.ts", False),
    ("DELETE", "{?}/:id", "removeUser", "src/routes/users.ts", False),
    ("GET", "/api/orders/open", "listOrders", "src/routes/orders.ts", True),
    ("GET", "/api/orders/closed", "listOrders", "src/routes/orders.ts", True),
    ("ALL", "/api/orders/audit", "audit", "src/routes/orders.ts", True),
    ("GET", "`/by/${kind}`", "listOrders", "src/routes/orders.ts", False),
    ("PUT", "/old/thing", "", "src/legacy.js", True),
}

DEPENDENCIES: set[tuple[str, str | None, str]] = {
    ("express", "^4.19.0", "runtime"),
    ("@scope/logger", "1.0.0", "runtime"),
    ("typescript", "~5.9.0", "development"),
    ("react", ">=18", "peer"),
    ("fsevents", "*", "optional"),
}
