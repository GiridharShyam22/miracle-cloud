import React from 'react'

export function Card({
  children,
  className = '',
}: {
  children: React.ReactNode
  className?: string
}) {
  return (
    <div className={`rounded-2xl border border-[#E5E5E2] bg-white ${className}`}>
      {children}
    </div>
  )
}

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'outline' | 'danger'
}) {
  const styles = {
    primary: 'bg-[#181818] text-white hover:bg-[#2E2E2E] border border-[#181818]',
    secondary: 'bg-[#F3F3F1] text-[#181818] hover:bg-[#E7E7E3] border border-[#E5E5E2]',
    outline: 'bg-white text-[#181818] border border-[#D4D4D0] hover:bg-[#F6F6F4]',
    danger: 'bg-white text-[#181818] border border-[#181818] hover:bg-[#181818] hover:text-white',
  }
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-colors disabled:opacity-45 disabled:cursor-not-allowed ${styles[variant]} ${className}`}
      {...props}
    />
  )
}

export function Badge({
  children,
  tone = 'neutral',
}: {
  children: React.ReactNode
  tone?: 'neutral' | 'outline' | 'solid'
}) {
  const tones = {
    neutral: 'bg-[#F3F3F1] text-[#3F3F3F] border-[#E5E5E2]',
    outline: 'bg-white text-[#181818] border-[#D4D4D0]',
    solid: 'bg-[#181818] text-white border-[#181818]',
  }
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${tones[tone]}`}
    >
      {children}
    </span>
  )
}

export function Input({
  label,
  error,
  className = '',
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & { label?: string; error?: string }) {
  return (
    <label className="block space-y-1.5">
      {label && <span className="text-xs font-medium text-[#3F3F3F]">{label}</span>}
      <input
        className={`w-full rounded-xl border border-[#D4D4D0] bg-white px-3.5 py-2 text-sm text-[#181818] placeholder:text-[#9A9A95] focus:border-[#181818] focus:outline-none focus:ring-2 focus:ring-[#181818]/10 ${className}`}
        {...props}
      />
      {error && <span className="text-xs font-medium text-[#181818] underline">{error}</span>}
    </label>
  )
}

export function PageHeader({
  title,
  subtitle,
  action,
}: {
  title: string
  subtitle: string
  action?: React.ReactNode
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#181818]">{title}</h1>
        <p className="mt-1 text-sm text-[#666660]">{subtitle}</p>
      </div>
      {action}
    </div>
  )
}
