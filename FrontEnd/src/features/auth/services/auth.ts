import { requestJson } from '../../../lib/api/client'

export type UserRole =
  | 'PROCUREMENT'
  | 'LEGAL'
  | 'FINANCE'
  | 'SECURITY'
  | 'BUSINESS_OWNER'
  | 'ADMIN'

export interface UserSummary {
  id: string
  full_name: string
  email: string
  role: UserRole
  department: string | null
}

export interface LoginResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: UserSummary
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export function isUserRole(value: unknown): value is UserRole {
  return (
    typeof value === 'string' &&
    [
      'PROCUREMENT',
      'LEGAL',
      'FINANCE',
      'SECURITY',
      'BUSINESS_OWNER',
      'ADMIN',
    ].includes(value)
  )
}

export function isUserSummary(value: unknown): value is UserSummary {
  return (
    isRecord(value) &&
    typeof value.id === 'string' &&
    typeof value.full_name === 'string' &&
    typeof value.email === 'string' &&
    isUserRole(value.role) &&
    (typeof value.department === 'string' || value.department === null)
  )
}

function isLoginResponse(value: unknown): value is LoginResponse {
  return (
    isRecord(value) &&
    typeof value.access_token === 'string' &&
    value.token_type === 'bearer' &&
    typeof value.expires_in === 'number' &&
    isUserSummary(value.user)
  )
}

export async function signIn(
  email: string,
  password: string,
): Promise<LoginResponse> {
  const payload = await requestJson('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })

  if (!isLoginResponse(payload)) {
    throw new Error('The API returned an invalid sign-in response.')
  }

  return payload
}
