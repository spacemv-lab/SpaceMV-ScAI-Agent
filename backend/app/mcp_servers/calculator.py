from fastmcp import FastMCP

mcp = FastMCP("calculator")

@mcp.tool()
def add(a: float, b: float) -> str:
    """
    计算两个数的和
    
    Args:
        a: 第一个数
        b: 第二个数
    
    Returns:
        两个数的和
    """
    result = a + b
    return f"{a} + {b} = {result}"

@mcp.tool()
def subtract(a: float, b: float) -> str:
    """
    计算两个数的差
    
    Args:
        a: 第一个数
        b: 第二个数
    
    Returns:
        两个数的差
    """
    result = a - b
    return f"{a} - {b} = {result}"

@mcp.tool()
def multiply(a: float, b: float) -> str:
    """
    计算两个数的积
    
    Args:
        a: 第一个数
        b: 第二个数
    
    Returns:
        两个数的积
    """
    result = a * b
    return f"{a} × {b} = {result}"

@mcp.tool()
def divide(a: float, b: float) -> str:
    """
    计算两个数的商
    
    Args:
        a: 被除数
        b: 除数
    
    Returns:
        两个数的商，如果除数为0则返回错误信息
    """
    if b == 0:
        return "错误：除数不能为0"
    result = a / b
    return f"{a} ÷ {b} = {result}"

@mcp.tool()
def power(base: float, exponent: float) -> str:
    """
    计算一个数的幂
    
    Args:
        base: 底数
        exponent: 指数
    
    Returns:
        底数的指数次方
    """
    result = base ** exponent
    return f"{base}^{exponent} = {result}"

if __name__ == "__main__":
    mcp.run()
