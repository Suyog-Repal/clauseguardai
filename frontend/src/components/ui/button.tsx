import type { ComponentProps } from 'react'
import { cva, type VariantProps } from 'class-variance-authority'
import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

export const buttonVariants = cva(
  'inline-flex h-10 items-center justify-center gap-2 rounded-md text-sm font-semibold whitespace-nowrap transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        default: 'bg-plum px-4 text-white hover:bg-plum-dark',
        outline: 'border border-line bg-paper px-3.5 hover:border-plum hover:text-plum',
        ghost: 'px-3 text-soft hover:bg-ink/5 hover:text-ink',
        icon: 'size-10 text-soft hover:bg-ink/5 hover:text-ink',
      },
    },
    defaultVariants: { variant: 'default' },
  },
)

export function Button({ className, variant, ...props }:
  ComponentProps<'button'> & VariantProps<typeof buttonVariants>) {
  return <button type="button" className={twMerge(clsx(buttonVariants({ variant }), className))} {...props} />
}
