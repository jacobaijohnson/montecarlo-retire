/**
 * Console-only email transport for Better Auth password reset.
 *
 * Reset links are logged to stdout (visible in Docker logs).
 * The server admin retrieves the link and provides it to the user.
 *
 * This is intentional for a self-hosted app: no SMTP dependency,
 * no external service, zero configuration. The admin owns the
 * server and has access to the logs.
 */

interface SendEmailOptions {
  to: string;
  subject: string;
  text: string;
  html?: string;
}

/**
 * Log the email to the console. The admin retrieves the reset URL
 * from `docker logs` or the container's stdout.
 */
export async function sendEmail(options: SendEmailOptions): Promise<void> {
  console.log("");
  console.log("━".repeat(60));
  console.log("  PASSWORD RESET REQUEST");
  console.log("━".repeat(60));
  console.log(`  To:      ${options.to}`);
  console.log(`  Subject: ${options.subject}`);
  console.log("");
  console.log(`  ${options.text}`);
  console.log("━".repeat(60));
  console.log("");
}
