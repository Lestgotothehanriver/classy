import React from "react";
import { PageHeading } from "./design";
import { MobileBackAction } from "./shared";

/** 전용 작성 화면의 너비, 제목과 뒤로 가기 레이아웃을 제공합니다. */
export function FullScreenFormPage({ title, onBack, backLabel, className = "", children, overlay }) {
  return (
    <main className={`student-post-editor-page ${className}`.trim()}>
      <div className="student-post-editor-content">
        <PageHeading title={title}>
          <MobileBackAction type="button" onClick={onBack}>{backLabel}</MobileBackAction>
        </PageHeading>
        {children}
      </div>
      {overlay}
    </main>
  );
}
