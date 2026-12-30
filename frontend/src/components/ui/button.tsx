import type { ComponentProps } from 'react'
import { cva, type VariantProps } from 'class-variance-authority'
import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 rounded-lg text-sm font-semibold transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4',
  {
    variants: {
      variant: {
        default: 'bg-blue-700 text-white hover:bg-blue-800 px-5 h-10 shadow-sm',
        ghost: 'size-9 hover:bg-slate-500/15',
      },
    },
    defaultVariants: { variant: 'default' },
  },
)

export function Button({ className, variant, ...props }:
  ComponentProps<'button'> & VariantProps<typeof buttonVariants>) {
  return <button type="button" className={twMerge(clsx(buttonVariants({ variant }), className))} {...props} />
}

