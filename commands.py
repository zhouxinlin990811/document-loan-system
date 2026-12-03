"""Command grammar; parsing never writes data."""
import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Command:
    student_id: str
    returning: bool
    documents: tuple[str, ...]


def parse(raw: str) -> Command:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 200:
        raise ValueError('200文字以内で入力してください。')
    text = unicodedata.normalize('NFKC', raw).lower().strip()
    numbers = list(re.finditer(r'[0-9]+', text))
    if len(numbers) != 1 or len(numbers[0].group()) > 20:
        raise ValueError('学籍番号を1つ入力してください。例：2507001 在留カード パスポート')
    number = numbers[0]
    student = number.group()
    text = text[:number.start()] + ' ' + text[number.end():]
    aliases = {'在留カード': 'RESIDENCE_CARD', '在留卡': 'RESIDENCE_CARD',
               'residence card': 'RESIDENCE_CARD', 'residence': 'RESIDENCE_CARD', 'passport': 'PASSPORT',
               'パスポート': 'PASSPORT', '护照': 'PASSPORT', '護照': 'PASSPORT'}
    returns = {'返却しました', '返却します', '返却する', '返却済み', '返しました', '返します',
               '返す', '返却', '返還', 'return', 'returned', '归还', '歸還', '还了', '還了', '还', '還'}
    borrows = {'借りました', '借ります', '借りる', '貸しました', '貸します', '貸し出し',
               '貸し出す', '貸出', '借出', '借了', '借', 'borrow', 'loan'}
    all_words = {'すべて', '全て', '全部', '両方', '都', '一起'}
    fillers = {'学籍番号', '学生番号', '学号', '學號', 'お願いします', 'ください', 'です',
               'を', 'と', 'の', 'は', 'も', '和', '及', '跟', 'and', 'please'}
    tokens = aliases.keys() | returns | borrows | all_words | fillers
    pattern = re.compile('|'.join(re.escape(token) for token in sorted(tokens, key=len, reverse=True)))
    documents = []
    returning = False
    borrowing = False
    all_requested = False
    remainder = []
    position = 0
    # Every non-separator must be recognized; never silently discard unknown text.
    for match in pattern.finditer(text):
        remainder.append(text[position:match.start()])
        position = match.end()
        word = match.group()
        if word in aliases:
            if aliases[word] in documents:
                raise ValueError('同じ証明書が重複しています。')
            documents.append(aliases[word])
        elif word in returns:
            returning = True
        elif word in borrows:
            borrowing = True
        elif word in all_words:
            all_requested = True
    remainder.append(text[position:])
    unknown = re.sub(r'[\s,、。・/／+＆&:;!！「」『』()\[\]"\'。]+', '', ''.join(remainder))
    if unknown:
        raise ValueError(f'「{unknown}」の意味を確認できませんでした。例：{student} パスポート 返却')
    if borrowing and returning:
        raise ValueError('貸出と返却は分けて登録してください。')
    if all_requested and (not returning or documents):
        raise ValueError('すべて返却する場合は「学籍番号 全部返却」、一部の場合は証明書名を入力してください。')
    if not returning and not documents:
        raise ValueError('貸出する証明書を入力してください。例：2507001 在留カードパスポート')
    return Command(student, returning, tuple(documents))
