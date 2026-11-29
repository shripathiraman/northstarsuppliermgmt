interface FieldErrorProps {
  id: string;
  message: string | null | undefined;
}

export function FieldError({ id, message }: FieldErrorProps) {
  if (!message) return null;
  return (
    <p id={id} role="alert" className="mt-1 text-xs font-medium text-[var(--color-destructive)]">
      {message}
    </p>
  );
}
