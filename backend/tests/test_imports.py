"""导入健康检查：目标 Python 版本上必须能建类、能解析注解。

起因：`TopicService` 定义了 `list()` 方法，类体后续的 `list[...]` 注解在 Python 3.12 会立即
求值、被同名方法遮蔽，建类直接 TypeError；本地跑 3.14（注解延迟求值）完全看不出来，CI 才炸。
两条断言：模块能导入；没有 future import 的模块里，类体不得用被遮蔽的内置名做注解。
"""

import ast
import importlib
import pkgutil
from pathlib import Path

import app as app_package

BUILTIN_NAMES = {"list", "dict", "set", "tuple", "frozenset", "str", "int", "float", "bool", "type"}
APP_DIR = Path(app_package.__file__).resolve().parent


def _annotated_names(node: ast.AST) -> set[str]:
    targets = list(getattr(getattr(node, "args", None), "args", []) or [])
    targets += list(getattr(getattr(node, "args", None), "kwonlyargs", []) or [])
    names: set[str] = set()
    for arg in targets:
        annotation = getattr(arg, "annotation", None)
        if annotation is not None:
            names |= {n.id for n in ast.walk(annotation) if isinstance(n, ast.Name)}
    returns = getattr(node, "returns", None)
    if returns is not None:
        names |= {n.id for n in ast.walk(returns) if isinstance(n, ast.Name)}
    return names


def _has_future_annotations(tree: ast.Module) -> bool:
    return any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(alias.name == "annotations" for alias in node.names)
        for node in tree.body
    )


def test_modules_import_cleanly() -> None:
    failures: list[str] = []
    for module_info in pkgutil.walk_packages(app_package.__path__, prefix="app."):
        try:
            importlib.import_module(module_info.name)
        except Exception as error:  # 导入失败就是被测缺陷，不做补偿
            failures.append(f"{module_info.name}: {type(error).__name__}: {error}")
    assert failures == [], "模块导入失败：\n" + "\n".join(failures)


def test_class_annotations_not_shadowed_by_methods() -> None:
    failures: list[str] = []
    for path in sorted(APP_DIR.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if _has_future_annotations(tree):
            continue
        for cls in [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]:
            defined: dict[str, int] = {}
            for item in cls.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for name in sorted(_annotated_names(item) & BUILTIN_NAMES & set(defined)):
                        failures.append(
                            f"{path.relative_to(APP_DIR.parent)}:{item.lineno} "
                            f"{cls.name} 的注解用了 {name}，被第 {defined[name]} 行的同名方法遮蔽"
                        )
                    defined[item.name] = item.lineno
    assert failures == [], "注解会被同名方法遮蔽（3.12 下建类即报错）：\n" + "\n".join(failures)
