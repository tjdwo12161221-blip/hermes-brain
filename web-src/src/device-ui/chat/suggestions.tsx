import type { ComponentProps } from "react"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

// shadcn.io suggestion 꼴: 옆으로 넘기는 칩 줄 (끝이 흐려짐). 칩 = Button outline sm, 폰에선 44 px.

export function Suggestions({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      role="group"
      className={cn("hd-noscroll flex scroll-fade-x gap-2 overflow-x-auto overscroll-x-contain", className)}
      data-slot="suggestions"
      {...props}
    />
  )
}

export function Suggestion({
  text,
  onPick,
  className,
  ...props
}: Omit<ComponentProps<typeof Button>, "onClick" | "children"> & { text: string; onPick: () => void }) {
  return (
    <Button
      className={cn("shrink-0 max-md:h-11 max-md:px-4", className)}
      onClick={onPick}
      size="sm"
      variant="outline"
      data-slot="suggestion"
      {...props}
    >
      {text}
    </Button>
  )
}
