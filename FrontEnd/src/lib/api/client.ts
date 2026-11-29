const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

export class ApiError extends Error {
  public readonly status: number

  constructor(
    message: string,
    status: number,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function getErrorMessage(payload: unknown): string | undefined {
  if (!isRecord(payload) || !isRecord(payload.error)) {
    return undefined
  }

  return typeof payload.error.message === 'string'
    ? payload.error.message
    : undefined
}

export async function requestJson(
  path: string,
  options: RequestInit = {},
): Promise<unknown> {
  let response: Response

  try {
    response = await fetch(`${API_BASE_URL}${path}`, options)
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error('Could not reach the API. Check that the backend is running.')
    }
    throw error
  }

  const responseText = await response.text()
  let payload: unknown

  try {
    payload = JSON.parse(responseText)
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new Error('The API returned an invalid response.')
    }
    throw error
  }

  if (!response.ok) {
    throw new ApiError(
      getErrorMessage(payload) ?? `The API request failed (${response.status}).`,
      response.status,
    )
  }

  return payload
}
