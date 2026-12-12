#!/usr/bin/env node
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js'
import { createApiClient } from './api.js'
import {
  getFlagShape,
  handleGetFlag,
  handleListFlags,
  handleToggleFlag,
  toggleFlagShape,
} from './tools.js'

const apiUrl = process.env.FLAGS_API_URL ?? 'http://localhost:3000/api/v1'
const api = createApiClient(apiUrl)

const server = new McpServer({ name: 'feature-flags', version: '0.1.0' })

server.registerTool(
  'list_flags',
  {
    title: 'List feature flags',
    description: 'List every feature flag with its enabled state and version per environment.',
    annotations: { readOnlyHint: true },
  },
  () => handleListFlags(api),
)

server.registerTool(
  'get_flag',
  {
    title: 'Get a feature flag',
    description: 'Get one feature flag by key, including its state in each environment.',
    inputSchema: getFlagShape,
    annotations: { readOnlyHint: true },
  },
  (args) => handleGetFlag(api, args),
)

server.registerTool(
  'toggle_flag',
  {
    title: 'Enable or disable a feature flag',
    description:
      'Turn a feature flag on or off in one environment. Changes in prod require confirm: true; ' +
      'only set it after the user has explicitly approved the production change.',
    inputSchema: toggleFlagShape,
    annotations: { destructiveHint: true, idempotentHint: true },
  },
  (args) => handleToggleFlag(api, args),
)

await server.connect(new StdioServerTransport())
// stdout carries the protocol; diagnostics go to stderr.
console.error(`feature-flags MCP server ready (API: ${apiUrl})`)
