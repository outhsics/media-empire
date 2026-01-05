#!/bin/bash

# ============================================================
# Media Empire - M4 Mac 一键启动脚本
# 针对 Apple Silicon M4 (16GB) 优化
# ============================================================

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# 项目根目录
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$PROJECT_ROOT/backend"
WEB_DIR="$PROJECT_ROOT/web"
OUTPUTS_DIR="$PROJECT_ROOT/outputs"
VENV_DIR="$PROJECT_ROOT/.venv"

# 打印带颜色的消息
print_info() {
    echo -e "${CYAN}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 打印横幅
print_banner() {
    echo -e "${CYAN}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║                                                              ║"
    echo "║   ███╗   ███╗███████╗██████╗ ██╗ █████╗                     ║"
    echo "║   ████╗ ████║██╔════╝██╔══██╗██║██╔══██╗                    ║"
    echo "║   ██╔████╔██║█████╗  ██║  ██║██║███████║                    ║"
    echo "║   ██║╚██╔╝██║██╔══╝  ██║  ██║██║██╔══██║                    ║"
    echo "║   ██║ ╚═╝ ██║███████╗██████╔╝██║██║  ██║                    ║"
    echo "║   ╚═╝     ╚═╝╚══════╝╚═════╝ ╚═╝╚═╝  ╚═╝                    ║"
    echo "║                                                              ║"
    echo "║   ███████╗███╗   ███╗██████╗ ██╗██████╗ ███████╗            ║"
    echo "║   ██╔════╝████╗ ████║██╔══██╗██║██╔══██╗██╔════╝            ║"
    echo "║   █████╗  ██╔████╔██║██████╔╝██║██████╔╝█████╗              ║"
    echo "║   ██╔══╝  ██║╚██╔╝██║██╔═══╝ ██║██╔══██╗██╔══╝              ║"
    echo "║   ███████╗██║ ╚═╝ ██║██║     ██║██║  ██║███████╗            ║"
    echo "║   ╚══════╝╚═╝     ╚═╝╚═╝     ╚═╝╚═╝  ╚═╝╚══════╝            ║"
    echo "║                                                              ║"
    echo "║   AIGC 内容工厂 - M4 Mac 16GB 优化版                        ║"
    echo "║                                                              ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

# 检查系统要求
check_requirements() {
    print_info "检查系统要求..."
    
    # 检查 Python
    if ! command -v python3 &> /dev/null; then
        print_error "未找到 Python3，请先安装 Python 3.10+"
        exit 1
    fi
    
    PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
    print_info "Python 版本: $PYTHON_VERSION"
    
    # 检查 FFmpeg
    if ! command -v ffmpeg &> /dev/null; then
        print_warning "未找到 FFmpeg"
        print_info "正在安装 FFmpeg..."
        
        if [[ "$OSTYPE" == "darwin"* ]]; then
            # macOS
            if command -v brew &> /dev/null; then
                brew install ffmpeg
            else
                print_error "请先安装 Homebrew: /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
                exit 1
            fi
        elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
            # Linux
            sudo apt-get update && sudo apt-get install -y ffmpeg
        fi
    fi
    
    FFMPEG_VERSION=$(ffmpeg -version | head -n1)
    print_info "FFmpeg: $FFMPEG_VERSION"
    
    # 检查 VideoToolbox (macOS)
    if [[ "$OSTYPE" == "darwin"* ]]; then
        if ffmpeg -encoders 2>/dev/null | grep -q "h264_videotoolbox"; then
            print_success "VideoToolbox 硬件加速可用"
        else
            print_warning "VideoToolbox 不可用，将使用软件编码"
        fi
    fi
    
    print_success "系统要求检查完成"
}

# 创建 Python 虚拟环境
setup_venv() {
    print_info "设置 Python 虚拟环境..."
    
    if [ ! -d "$VENV_DIR" ]; then
        python3 -m venv "$VENV_DIR"
        print_success "虚拟环境创建完成: $VENV_DIR"
    else
        print_info "虚拟环境已存在"
    fi
    
    # 激活虚拟环境
    source "$VENV_DIR/bin/activate"
    
    # 升级 pip
    pip install --upgrade pip
    
    # 安装依赖
    print_info "安装 Python 依赖..."
    pip install -r "$PROJECT_ROOT/requirements.txt"
    
    print_success "Python 环境设置完成"
}

# 创建目录结构
setup_directories() {
    print_info "创建目录结构..."
    
    mkdir -p "$OUTPUTS_DIR"
    mkdir -p "$PROJECT_ROOT/logs"
    mkdir -p "$PROJECT_ROOT/models"
    
    print_success "目录结构创建完成"
}

# 创建软链接
setup_symlinks() {
    print_info "创建软链接..."
    
    # 检查 web 目录是否存在
    if [ -d "$WEB_DIR" ]; then
        ASSETS_LINK="$WEB_DIR/public/assets"
        
        # 如果软链接已存在，先删除
        if [ -L "$ASSETS_LINK" ]; then
            rm "$ASSETS_LINK"
        fi
        
        # 创建软链接
        ln -s "$OUTPUTS_DIR" "$ASSETS_LINK"
        print_success "软链接创建完成: $ASSETS_LINK -> $OUTPUTS_DIR"
    else
        print_warning "Web 目录不存在，跳过软链接创建"
    fi
}

# 配置环境变量
setup_env() {
    print_info "配置环境变量..."
    
    if [ ! -f "$PROJECT_ROOT/.env" ]; then
        if [ -f "$PROJECT_ROOT/.env.example" ]; then
            cp "$PROJECT_ROOT/.env.example" "$PROJECT_ROOT/.env"
            print_warning "已创建 .env 文件，请编辑并填入 API Key"
        fi
    else
        print_info ".env 文件已存在"
    fi
}

# 启动后端服务
start_backend() {
    print_info "启动后端服务..."
    
    cd "$PROJECT_ROOT"
    source "$VENV_DIR/bin/activate"
    
    # 设置 Python 路径
    export PYTHONPATH="$PROJECT_ROOT:$PYTHONPATH"
    
    # 启动 uvicorn
    python -m uvicorn backend.api.main:app \
        --host 0.0.0.0 \
        --port 8000 \
        --reload \
        --log-level info
}

# 启动前端服务 (如果存在)
start_frontend() {
    if [ -d "$WEB_DIR" ] && [ -f "$WEB_DIR/package.json" ]; then
        print_info "启动前端服务..."
        cd "$WEB_DIR"
        
        # 检查 node_modules
        if [ ! -d "node_modules" ]; then
            print_info "安装前端依赖..."
            npm install
        fi
        
        npm run dev &
        print_success "前端服务已启动"
    fi
}

# 显示帮助信息
show_help() {
    echo "用法: $0 [命令]"
    echo ""
    echo "命令:"
    echo "  setup     - 完整安装 (检查环境 + 创建虚拟环境 + 安装依赖)"
    echo "  start     - 启动后端服务"
    echo "  dev       - 开发模式 (后端 + 前端)"
    echo "  check     - 仅检查系统要求"
    echo "  clean     - 清理虚拟环境和缓存"
    echo "  help      - 显示此帮助信息"
    echo ""
    echo "示例:"
    echo "  $0 setup   # 首次安装"
    echo "  $0 start   # 启动服务"
}

# 清理
clean() {
    print_info "清理环境..."
    
    if [ -d "$VENV_DIR" ]; then
        rm -rf "$VENV_DIR"
        print_success "虚拟环境已删除"
    fi
    
    find "$PROJECT_ROOT" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    find "$PROJECT_ROOT" -type f -name "*.pyc" -delete 2>/dev/null || true
    
    print_success "清理完成"
}

# 主函数
main() {
    print_banner
    
    case "${1:-setup}" in
        setup)
            check_requirements
            setup_venv
            setup_directories
            setup_symlinks
            setup_env
            print_success "安装完成！"
            echo ""
            print_info "下一步:"
            echo "  1. 编辑 .env 文件，填入 DEEPSEEK_API_KEY"
            echo "  2. 运行 '$0 start' 启动服务"
            echo "  3. 访问 http://localhost:8000/api/docs 查看 API 文档"
            ;;
        start)
            start_backend
            ;;
        dev)
            start_frontend
            start_backend
            ;;
        check)
            check_requirements
            ;;
        clean)
            clean
            ;;
        help|--help|-h)
            show_help
            ;;
        *)
            print_error "未知命令: $1"
            show_help
            exit 1
            ;;
    esac
}

# 运行主函数
main "$@"
