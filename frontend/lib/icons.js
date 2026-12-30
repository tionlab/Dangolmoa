// 툴 이름 → Lucide 아이콘. 새 기본 툴이 생기면 여기에 추가. 도메인 툴은 lib/tools.js 의 아이콘을 쓴다.
import {
  Bot, Code, Database, FilePen, FilePenLine, FileText, FolderSearch, Globe, ListTodo,
  MessageCircleQuestion, Search, SquareTerminal, TextSearch, Wrench,
} from 'lucide-react';
import { findTool } from './tools';

const BY_NAME = {
  web_search: Search,
  web_fetch: Globe,
  read_file: FileText,
  write_file: FilePen,
  edit_file: FilePenLine,
  list_files: FolderSearch,
  grep: TextSearch,
  bash: SquareTerminal,
  run_python: Code,
  spawn_agent: Bot,
  todo: ListTodo,
  ask_user: MessageCircleQuestion,
};

export function toolIcon(name) {
  if (BY_NAME[name]) return BY_NAME[name];
  const t = findTool(name);
  if (t) return t.icon;
  if (/^[a-z]\d+_/.test(name || '')) return Database;
  return Wrench;
}
