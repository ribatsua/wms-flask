import html.parser
import os

class MyHTMLParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.errors = []
        self.stack = []
        
    def handle_starttag(self, tag, attrs):
        # 忽略自闭合标签
        if tag in ['br', 'hr', 'img', 'input', 'meta', 'link']:
            return
        
        self.stack.append(tag)
        
    def handle_endtag(self, tag):
        if not self.stack:
            self.errors.append(f"未匹配的结束标签: </{tag}>")
            return
        
        last_tag = self.stack.pop()
        if last_tag != tag:
            self.errors.append(f"标签不匹配: <{last_tag}> 应该匹配 </{last_tag}>, 但实际匹配 </{tag}>")
            
    def handle_startendtag(self, tag, attrs):
        # 忽略自闭合标签
        pass
        
    def check_file(self, file_path):
        if not os.path.exists(file_path):
            self.errors.append(f"文件不存在: {file_path}")
            return
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
            self.feed(content)
            
            # 检查是否有未闭合的标签
            while self.stack:
                tag = self.stack.pop()
                self.errors.append(f"未闭合的标签: <{tag}>")
                
        except Exception as e:
            self.errors.append(f"解析文件时出错: {str(e)}")
            
    def print_errors(self):
        if not self.errors:
            print("HTML文件语法正确，没有发现任何错误。")
        else:
            print("HTML文件语法错误:")
            for error in self.errors:
                print(f"  - {error}")


# 检查ledger.html文件
parser = MyHTMLParser()
parser.check_file('templates/ledger.html')
parser.print_errors()