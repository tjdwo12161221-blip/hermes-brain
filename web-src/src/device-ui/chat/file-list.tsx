import { useState } from "react"
import { ChevronRightIcon, CircleAlertIcon, FileCodeIcon, FileTextIcon, ImageIcon } from "lucide-react"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Item, ItemActions, ItemContent, ItemDescription, ItemGroup, ItemMedia, ItemTitle } from "@/components/ui/item"
import { Spinner } from "@/components/ui/spinner"
import { type DeviceView, type DocFile } from "../bridge"
import { DocViewer } from "./doc-viewer"

// 답 속 파일 줄 = shadcn Item (단추). 누르면 옆 칸 큰 창 뷰어 (doc-viewer.tsx) 가 열림. 기기 화면에 여는 건 그 창의 「기기 화면」.
// 뷰어가 이 파일을 그리는 중이면 Spinner, 못 열었으면 Alert.

const ICON = { pdf: FileTextIcon, html: FileCodeIcon, img: ImageIcon }
const KIND = { pdf: "PDF", html: "HTML", img: "그림" }

export function FileList({ sid, files, view }: { sid: string; files: DocFile[]; view: DeviceView | null }) {
  const [open, setOpen] = useState<DocFile | null>(null)
  if (!files.length) return null
  return (
    <>
    <ItemGroup className="max-w-[86%] gap-1.5 self-start" aria-label="답 속 파일" data-slot="file-list">
      {files.map((f) => {
        const Icon = ICON[f.kind] ?? FileTextIcon
        const v = view && view.sid === sid && view.path === f.path ? view : null
        return (
          <div key={f.path} role="listitem" className="flex flex-col gap-1.5">
            <Item
              size="sm"
              variant="outline"
              className="cursor-pointer text-start hover:bg-muted max-md:min-h-11"
              render={<button type="button" onClick={() => setOpen(f)} />}
              data-slot="file-item"
              data-kind={f.kind}
              title={f.path}
            >
              <ItemMedia variant="icon">
                <Icon aria-hidden="true" />
              </ItemMedia>
              <ItemContent className="min-w-0">
                <ItemTitle className="w-full truncate">{f.name}</ItemTitle>
                <ItemDescription className="truncate">
                  {v?.state === "ok" ? `${KIND[f.kind]} · 기기 화면 ${v.page} / ${v.pages} 쪽` : `${KIND[f.kind]} · 눌러서 크게 보기`}
                </ItemDescription>
              </ItemContent>
              <ItemActions>
                {v?.state === "load" ? (
                  <Spinner aria-label="그리는 중" />
                ) : (
                  <ChevronRightIcon className="size-4 text-muted-foreground" aria-hidden="true" />
                )}
              </ItemActions>
            </Item>
            {v?.state === "err" ? (
              <Alert variant="destructive" data-slot="file-error">
                <CircleAlertIcon aria-hidden="true" />
                <AlertTitle>{v.error || "못 열었어요"}</AlertTitle>
                <AlertDescription className="break-all">{f.name}</AlertDescription>
              </Alert>
            ) : null}
          </div>
        )
      })}
    </ItemGroup>
    <DocViewer sid={sid} file={open} onClose={() => setOpen(null)} />
    </>
  )
}
