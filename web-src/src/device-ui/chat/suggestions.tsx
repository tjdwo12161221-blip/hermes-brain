import type { ComponentProps } from "react"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

// shadcn.io suggestion 꼴: 칩 줄. 넘치면 줄바꿈 (후보 3 ~ 4 개가 한눈에 다 보이게). 칩 = Button outline sm, 폰에선 44 px.

export function Suggestions({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      role="group"
      className={cn("flex flex-wrap gap-2 max-md:gap-1.5", className)}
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
