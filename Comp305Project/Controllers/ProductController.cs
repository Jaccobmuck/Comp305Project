using Comp305Project.Models;
using Microsoft.AspNetCore.Mvc;
using System.Linq.Expressions;

namespace Comp305Project.Controllers
{
    [ApiController]
    [Route("api/[controller]")]
    public class ProductController :Controller
    {
        //get all items within product table
        [HttpGet("[action]")]
        public IActionResult getItems()
        {
            try
            {
                using (MyContext db = new MyContext())
                {
                    List<ProductModel> products = db.Products.ToList(); // routes to the list of the items within products
                    return new ObjectResult(products); // returns
                }
            }
            catch (Exception e)
            {
                Console.WriteLine("Error message "+e.Message + ", stack trace" + e.StackTrace);
                return BadRequest(e.Message);   // logs the errors and prints them to the console
            }

                
            
        }

    }
}
