import { isClerkAPIResponseError } from '@clerk/nextjs/errors'

const BROWSER_CHECK_MESSAGE =
  'Clerk could not finish checking your browser. Turn off your VPN and ad blocker, then try again.'

/** An error whose message is written for the person at the form. */
export class AuthFormError extends Error {}

/** Clerk's hooks return `{ error }` instead of throwing. */
export function throwOnError({ error }: { error: unknown }): void {
  if (error) throw error
}

/**
 * The form only collects email and password. Anything else the Clerk app
 * requires would leave the sign-up unfinished after the email is verified.
 */
export function missingFieldsError(fields: string[]): AuthFormError {
  if (fields.includes('protect_check')) return new AuthFormError(BROWSER_CHECK_MESSAGE)
  return new AuthFormError(
    `Your Clerk app also requires: ${fields.join(', ').replace(/_/g, ' ')}. In the Clerk dashboard, open User & authentication, make it optional, then sign up again.`,
  )
}

export function clerkMessage(err: unknown): string {
  if (err instanceof AuthFormError) return err.message
  if (isClerkAPIResponseError(err) && err.errors[0]?.longMessage) {
    return err.errors[0].longMessage
  }
  const code = err instanceof Error && 'code' in err ? String(err.code) : ''
  if (code.startsWith('protect_check')) return BROWSER_CHECK_MESSAGE
  return 'Something went wrong. Please try again.'
}
